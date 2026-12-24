"""The processing pipeline for one claim. Each stage writes its output to the claim row and the audit trail."""
import logging
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from ..core.config import get_settings
from ..core.db import session_scope
from ..models import Claim, Document, FraudFlag, PolicyRecord, SoapEvent, now
from ..services import audit, network
from ..services.adjudication.build import adjudicate_claim
from ..services.adjudication.engine import jsonable, rules_for
from ..services.extraction.merge import as_date, merge
from ..services.extraction.ocr import PageOCR, ocr_file
from ..services.extraction.parse import parse_file
from ..services.fraud.checks import bill_fingerprint, blocking, run_checks
from ..services.ingestion.files import FileRejected, download, store, validate, MIME
from ..services.policy import reader
from ..services.soap.client import SoapClient, SoapError

log = logging.getLogger("starr.pipeline")


def _trace(t):
    with session_scope() as s:
        s.add(SoapEvent(operation=t.operation, claim_id=t.claim_id, attempt=t.attempt, outcome=t.outcome, http_status=t.http_status,
                        latency_ms=t.latency_ms, request=t.request, response=t.response))


soap = SoapClient(on_trace=_trace)
_lookups = ThreadPoolExecutor(4, thread_name_prefix="lookup")


class ClaimError(Exception):
    """A failure that retrying will not fix; the message is shown to officers."""


def set_stage(cid: str, stage: str, progress: int, **extra):
    with session_scope() as s:
        c = s.get(Claim, cid)
        c.stage, c.progress = stage, progress
        for k, v in extra.items():
            setattr(c, k, v)


def attach(cid: str, files: list[tuple[str, bytes]], replace=False) -> list[str]:
    """Validate, store and link files. Returns rejection messages. With replace, the previous documents
    are dropped only once at least one new file is good."""
    good, rejected = [], []
    for name, data in files:
        try:
            good.append((name, data, *validate(data)))
        except FileRejected as e:
            rejected.append(f"{name}: {e}")
    with session_scope() as s:
        if replace and good:
            for d in s.scalars(select(Document).where(Document.claim_id == cid)):
                s.delete(d)
        for name, data, kind, pages in good:
            sha, rel = store(data, kind)
            s.add(Document(claim_id=cid, filename=name, sha256=sha, path=rel.as_posix(), mime=MIME[kind], size=len(data), page_count=pages))
    return rejected


def get_member(policy_number: str, cid: str | None = None) -> dict:
    """Live lookup first; a stored copy is used only if the core is unreachable, and says so."""
    try:
        p = soap.get_policy(policy_number, cid)
    except SoapError as e:
        if e.code == "POLICY_NOT_FOUND":
            raise ClaimError(f"Policy {policy_number} does not exist in the core system")
        with session_scope() as s:
            r = s.get(PolicyRecord, policy_number)
            if r:
                return {**r.data, "stale": True, "stale_reason": str(e)}
        raise
    with session_scope() as s:
        s.merge(PolicyRecord(policy_number=policy_number, data=p, fetched_at=now()))
    return p


def read_rejected(cid: str) -> list[str]:
    with session_scope() as s:
        return (s.get(Claim, cid).timings or {}).get("rejected_files", [])


def fetch(cid: str, urls: list[str]):
    got, errors = [], []
    for u in urls:
        try:
            got.append(download(u))
        except FileRejected as e:
            errors.append(f"{u.split('?')[0].rsplit('/', 1)[-1]}: {e}")
    errors += attach(cid, got, replace=True)
    if errors:
        audit.record("files_rejected", claim_id=cid, new={"errors": errors})
    if len(errors) >= len(urls):
        raise ClaimError("No usable file could be downloaded. " + "; ".join(errors))
    if errors:
        with session_scope() as s:
            c = s.get(Claim, cid)
            c.timings = {**(c.timings or {}), "rejected_files": errors}
    audit.record("documents_received", claim_id=cid, new={"files": [n for n, _ in got], "via": "network"})


def earlier_bills(cid: str) -> list[tuple[str, dict]]:
    """Bills received before this claim. Evaluation-API claims are copies kept apart from the real book:
    they never influence real claims, and when the same files already exist as a real claim the copy
    takes that claim's place in time instead of being called its duplicate."""
    with session_scope() as s:
        me = s.get(Claim, cid)
        mine, since = {d.sha256 for d in me.documents}, me.received_at
        q = select(Claim).where(Claim.id != cid, Claim.status == "ready").order_by(Claim.received_at)
        others = [(c, {d.sha256 for d in c.documents}) for c in s.scalars(q if me.source == "eval" else q.where(Claim.source != "eval"))]
        if me.source == "eval":
            twins = [c for c, files in others if files == mine]
            others = [(c, files) for c, files in others if files != mine]
            since = min([since, *(c.received_at for c in twins)])
            twin_ids = {c.id for c in twins}
            others = [(c, f) for c, f in others if c.source != "eval" or c.id not in twin_ids]
        return [(c.id, bill_fingerprint(c.extraction)) for c, _ in others if c.extraction and c.received_at < since]


def assess(cid: str, extraction: dict, member: dict) -> dict:
    """Fraud checks + adjudication on an extraction record. Also used after an officer corrects a field."""
    earlier = earlier_bills(cid)
    t0 = time.monotonic()
    flags = run_checks(extraction, member, earlier)
    t1 = time.monotonic()
    with session_scope() as s:
        in_network = network.of_claim(s, s.get(Claim, cid), extraction)
    result = jsonable(adjudicate_claim(extraction, member, blocking(flags), in_network))
    t2 = time.monotonic()
    if member.get("stale"):
        result["review"].append("Member data comes from a stored copy because the core system was unreachable.")
        result["needs_review"] = True
    if extraction["altered_copies"]:
        result["review"] += extraction["altered_copies"]
        result["needs_review"] = True
    if extraction["unparsed_rows"]:
        result["review"].append(f"{len(extraction['unparsed_rows'])} bill row(s) could not be read; check the bill image.")
        result["needs_review"] = True

    f = extraction["fields"]
    val = lambda k: f[k]["value"] if k in f else None  # noqa: E731
    with session_scope() as s:
        c = s.get(Claim, cid)
        old_flags = {(x.flag, tuple(x.related_claims)): x for x in c.flags}
        c.flags = [FraudFlag(**{**fl, "explanation": fl["explanation"]},
                             verification=(o.verification if (o := old_flags.get((fl["flag"], tuple(fl["related_claims"])))) else "open"),
                             verified_by=o.verified_by if o else None, note=o.note if o else None) for fl in flags]
        c.extraction, c.adjudication, c.policy_snapshot = extraction, result, member
        c.patient_name, c.hospital, c.diagnosis = val("patient_name"), val("hospital"), val("diagnosis")
        c.total_billed, c.bill_no, c.plan = val("total_billed"), val("bill_no"), member["plan"]
        c.payable_amount, c.recommendation, c.claim_type = result["payable_amount"], result["decision"], result["claim_type"]
    for fl in flags:
        audit.record("fraud_flag_raised", claim_id=cid, origin="deterministic", new={k: fl[k] for k in ("flag", "severity", "category", "explanation", "related_claims")})
    audit.record("adjudicated", claim_id=cid, origin="deterministic", new={
        "decision": result["decision"], "payable": result["payable_amount"], "clauses": result["clauses"], "rules_version": result["rules_version"], "claim_type": result["claim_type"], "in_network": in_network, "summary": result["summary"]})
    if not cid.startswith("EVAL-"):
        reader.submit(cid)  # waits until the queue is empty, so it does not slow this claim down
    return {"fraud": t1 - t0, "adjudication": t2 - t1}


def recalculate_outdated() -> list[str]:
    """After a rule change: undecided claims whose stored result used another rule set than the one for their admission date.
    Decided claims are never touched, and claims admitted before the change already have the right set."""
    with session_scope() as s:
        todo = [(c.id, c.extraction, c.policy_snapshot) for c in s.scalars(select(Claim).where(Claim.status == "ready", Claim.officer_status.in_(("pending", "query")), Claim.source != "eval"))
                if c.adjudication and c.adjudication["rules_version"] != rules_for(as_date(c.extraction["fields"].get("admission_date")))["version"]]
    for cid, x, member in todo:
        audit.record("rules_updated", claim_id=cid)
        try:
            assess(cid, x, member)
        except Exception:
            log.exception("recalculation failed")  # one bad record must not stop the server from starting
    return [t[0] for t in todo]


def process(cid: str, payload: dict):
    timings, t_all = {}, time.monotonic()

    def timed(name, fn, *a):
        t = time.monotonic()
        try:
            return fn(*a)
        finally:
            timings[name] = round(time.monotonic() - t, 3)

    set_stage(cid, "download", 5, status="processing", error=None, timings=None)
    if payload.get("urls"):
        timed("download", fetch, cid, payload["urls"])

    with session_scope() as s:
        claim = s.get(Claim, cid)
        policy_number, in_network = claim.policy_number, payload.get("network", (claim.extraction or {}).get("network"))
        docs = [(d.id, d.filename, d.path, d.sha256) for d in claim.documents]
    rejected = (payload.get("urls") or []) and read_rejected(cid)
    if not docs:
        raise ClaimError("The claim has no documents")

    # the core answers in 2-6 s, so ask while the pages are being read
    lookup = _lookups.submit(timed, "policy_lookup", get_member, policy_number, cid)
    set_stage(cid, "ocr", 15)
    parsed, t = [], time.monotonic()
    for i, (did, name, rel, sha) in enumerate(docs):
        with session_scope() as s:  # identical bytes were already read once: reuse the OCR
            cached = s.scalar(select(Document.ocr).where(Document.sha256 == sha, Document.ocr.is_not(None)).limit(1)) if not payload.get("fresh_ocr") else None
        pages = [PageOCR.from_dict(p) for p in cached] if cached else ocr_file(get_settings().files_dir / rel, get_settings().max_pages_per_file)
        parts = parse_file(pages)
        parsed += [(did, name, pd) for pd in parts]
        types = {n: pd.subtype or pd.doc_type for pd in parts for n in pd.pages}
        for pg in pages:
            pg.doc_type = types.get(pg.page)
        with session_scope() as s:
            d = s.get(Document, did)
            d.ocr, d.doc_type, d.type_confidence = [p.to_dict() for p in pages], (parts[0].subtype or parts[0].doc_type) if len(set(types.values())) < 2 else "mixed", min(p.type_confidence for p in parts)
        set_stage(cid, "ocr", 15 + int(50 * (i + 1) / len(docs)))
    timings["ocr"] = round(time.monotonic() - t, 3)

    set_stage(cid, "policy_lookup", 70)
    member = lookup.result()
    set_stage(cid, "extraction", 80)
    extraction = timed("extraction", merge, parsed, member)
    if in_network is not None:  # sent with an evaluation request; kept when the claim is processed again
        extraction["network"] = in_network
    with session_scope() as s:
        for did, first in extraction["duplicate_documents"].items():
            s.get(Document, int(did)).duplicate_of = first
    audit.record("extracted", claim_id=cid, origin="extracted", new={
        "fields": {k: {"value": v["value"], "raw": v["raw"], "document": v["document"], "page": v["page"], "confidence": v["confidence"], "status": v["status"]}
                   for k, v in extraction["fields"].items()}, "line_items": len(extraction["line_items"]), "missing": extraction["missing"]})
    set_stage(cid, "adjudication", 90)
    for k, v in assess(cid, extraction, member).items():
        timings[k] = round(v, 4)
    if rejected:
        timings["rejected_files"] = rejected
    timings["total"] = round(time.monotonic() - t_all, 3)
    set_stage(cid, "done", 100, status="ready", processed_at=now(), timings=timings)
    log.info("claim processed in %.1fs", timings["total"])
