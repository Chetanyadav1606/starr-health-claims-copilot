import csv
import io
import json
import re
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..core.config import get_settings
from ..core.db import get_db
from ..core.security import current_user
from ..models import AuditEvent, Claim, Decision, Document, User, now
from ..services import assistant, audit, decisions, network
from ..services.extraction.merge import REQUIRED
from ..services.extraction.ocr import render_pages
from ..services.ingestion.files import FileRejected, safe_name, validate
from ..services.policy.interpret import interpretations
from ..workers.pipeline import assess, attach
from ..workers.queue import enqueue

router = APIRouter(prefix="/api", tags=["claims"], dependencies=[Depends(current_user)])
SORTS = {k: getattr(Claim, k) for k in ("id", "patient_name", "hospital", "total_billed", "payable_amount", "received_at", "policy_number", "recommendation", "officer_status")}


def row(c: Claim) -> dict:
    return {"id": c.id, "policy_number": c.policy_number, "source": c.source, "status": c.status, "stage": c.stage, "progress": c.progress,
            "error": c.error, "patient_name": c.patient_name, "hospital": c.hospital, "diagnosis": c.diagnosis, "claim_type": c.claim_type,
            "plan": c.plan, "total_billed": c.total_billed, "payable_amount": c.payable_amount, "recommendation": c.recommendation,
            "officer_status": c.officer_status, "final_amount": c.final_amount, "assigned_to": c.assigned_to, "received_at": c.received_at,
            "processed_at": c.processed_at, "decided_at": c.decided_at,
            "flags": [{"flag": f.flag, "severity": f.severity, "category": f.category, "verification": f.verification} for f in c.flags],
            "needs_review": bool((c.adjudication or {}).get("needs_review"))}


def attention(q):
    """Undecided claims a person must look at: failed, recommended query, or flagged for review."""
    return q.where(Claim.officer_status == "pending", or_(Claim.status == "failed", Claim.recommendation == "query", Claim.flags.any()))


def filtered(q: str | None, status: str | None, officer_status: str | None, recommendation: str | None, plan: str | None, claim_type: str | None,
             flag: str | None, assigned: str | None, source: str | None, min_amount: float | None, max_amount: float | None, view: str | None, user: dict):
    s = select(Claim).options(selectinload(Claim.flags))
    if q:
        like = "%" + re.sub(r"([%_\\])", r"\\\1", q.strip()) + "%"
        s = s.where(or_(*(col.ilike(like, escape="\\") for col in (Claim.id, Claim.patient_name, Claim.hospital, Claim.policy_number, Claim.diagnosis, Claim.bill_no))))
    for col, v in ((Claim.status, status), (Claim.officer_status, officer_status), (Claim.recommendation, recommendation), (Claim.plan, plan), (Claim.claim_type, claim_type)):
        if v:
            s = s.where(col.in_(v.split(",")))
    s = s.where(Claim.source == source) if source else s.where(Claim.source != "eval")
    if flag == "any":
        s = s.where(Claim.flags.any())
    elif flag:
        from ..models import FraudFlag
        s = s.where(Claim.flags.any(FraudFlag.flag == flag))
    if assigned:
        s = s.where(Claim.assigned_to.is_(None) if assigned == "none" else Claim.assigned_to == (user["username"] if assigned == "me" else assigned))
    if min_amount is not None:
        s = s.where(Claim.total_billed >= min_amount)
    if max_amount is not None:
        s = s.where(Claim.total_billed <= max_amount)
    if view == "attention":
        s = attention(s)
    elif view == "review":
        s = s.where(Claim.officer_status == "pending", Claim.status == "ready")
    return s


def list_params(q: str | None = None, status: str | None = None, officer_status: str | None = None, recommendation: str | None = None,
                plan: str | None = None, claim_type: str | None = None, flag: str | None = None, assigned: str | None = None, source: str | None = None,
                min_amount: float | None = None, max_amount: float | None = None, view: str | None = None, user: dict = Depends(current_user)):
    return filtered(q, status, officer_status, recommendation, plan, claim_type, flag, assigned, source, min_amount, max_amount, view, user)


def ordered(s, sort: str):
    col = SORTS.get(sort.lstrip("-"))
    if col is None:
        raise HTTPException(422, "Unknown sort column")
    return s.order_by(col.desc().nulls_last() if sort.startswith("-") else col.asc().nulls_last(), Claim.id)


@router.get("/claims")
def list_claims(s=Depends(list_params), sort: str = "id", page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(s.order_by(None).subquery()))
    items = db.scalars(ordered(s, sort).offset((page - 1) * size).limit(size)).all()
    return {"items": [row(c) for c in items], "total": total, "page": page, "size": size}


@router.get("/claims/export.csv")
def export_claims(s=Depends(list_params), sort: str = "id", db: Session = Depends(get_db), user: dict = Depends(current_user)):
    cols = ["id", "policy_number", "patient_name", "hospital", "diagnosis", "plan", "claim_type", "total_billed", "payable_amount", "recommendation",
            "officer_status", "final_amount", "assigned_to", "status", "received_at", "decided_at"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols + ["fraud_flags"])
    # a leading = + - @ would run as a formula in Excel
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v  # noqa: E731
    rows = db.scalars(ordered(s, sort)).all()
    for c in rows:
        r = row(c)
        w.writerow([safe(r[k]) for k in cols] + [" ".join(f["flag"] for f in r["flags"])])
    audit.record("claims_exported", actor=user["username"], new={"rows": len(rows)})
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=claims.csv"})


@router.post("/claims", status_code=201)
def create_claim(claim_id: str = Form(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,63}$"), policy_number: str = Form(..., pattern=r"^[A-Za-z0-9\-]{3,40}$"),
                 files: list[UploadFile] = File(...), db: Session = Depends(get_db), user: dict = Depends(current_user)):
    s = get_settings()
    if claim_id.upper().startswith("EVAL-"):
        raise HTTPException(422, "The EVAL- prefix is reserved")
    if db.get(Claim, claim_id):
        raise HTTPException(409, f"Claim {claim_id} already exists")
    if len(files) > s.max_files_per_claim:
        raise HTTPException(422, f"At most {s.max_files_per_claim} files per claim")
    data, bad = [], []
    for f in files:
        b = f.file.read(s.max_file_mb * 1024 * 1024 + 1)
        try:
            validate(b)
            data.append((safe_name(f.filename or "document"), b))
        except FileRejected as e:
            bad.append(f"{f.filename}: {e}")
    if bad:
        raise HTTPException(422, "; ".join(bad))
    db.add(Claim(id=claim_id, policy_number=policy_number.upper(), source="upload"))
    db.commit()
    attach(claim_id, data)
    audit.record("claim_created", actor=user["username"], claim_id=claim_id, new={"policy_number": policy_number, "files": [n for n, _ in data]})
    enqueue(claim_id)
    return {"id": claim_id}


def load(db: Session, cid: str, ready=False) -> Claim:
    c = db.get(Claim, cid)
    if not c:
        raise HTTPException(404, "Claim not found")
    if ready and c.status != "ready":
        raise HTTPException(409, "The claim is still being processed")
    return c


@router.get("/claims/{cid}")
def get_claim(cid: str, db: Session = Depends(get_db)):
    c = load(db, cid)
    ready = c.status == "ready"
    flagged_by = [o.id for o in db.scalars(select(Claim).where(Claim.flags.any(), Claim.id != cid, Claim.source != "eval")) for f in o.flags if cid in (f.related_claims or [])] if ready else []
    return {
        **row(c), "timings": c.timings, "extraction": {k: v for k, v in (c.extraction or {}).items() if k != "readings"} or None,
        "adjudication": c.adjudication, "policy": c.policy_snapshot,
        "interpretations": interpretations(c.extraction, c.adjudication, c.policy_snapshot) if ready else [],
        "documents": [{"id": d.id, "filename": d.filename, "doc_type": d.doc_type, "type_confidence": d.type_confidence, "page_count": d.page_count,
                       "mime": d.mime, "size": d.size, "duplicate_of": d.duplicate_of,
                       "pages": [{"page": p["page"], "doc_type": p.get("doc_type"), "width": p["width"], "height": p["height"]} for p in d.ocr or []]} for d in c.documents],
        "fraud": [{"id": f.id, "flag": f.flag, "severity": f.severity, "category": f.category, "explanation": f.explanation, "evidence": f.evidence,
                   "related_claims": f.related_claims, "verification": f.verification, "verified_by": f.verified_by, "note": f.note} for f in c.flags],
        "referenced_by": sorted(set(flagged_by)),
        "decisions": [decision_row(d) for d in db.scalars(select(Decision).where(Decision.claim_id == cid).order_by(Decision.id.desc()))],
        "history": [{"id": e.id, "at": e.at, "actor": e.actor, "action": e.action, "origin": e.origin, "reason": e.reason, "old": e.old, "new": e.new}
                    for e in db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid).order_by(AuditEvent.id.desc()).limit(100))],
    }


def decision_row(d: Decision) -> dict:
    return {k: getattr(d, k) for k in ("id", "claim_id", "officer", "action", "amount", "is_override", "reason", "recommended", "recommended_amount", "created_at",
                                       "request_id", "soap_state", "soap_attempts", "soap_reference", "soap_status", "soap_error", "reconciled", "reconcile_detail")}


class DecisionIn(BaseModel):
    action: str = Field(pattern="^(approve|partial|reject|query)$")
    amount: float | None = None
    reason: str | None = Field(None, max_length=1000)


@router.post("/claims/{cid}/decision")
def post_decision(cid: str, body: DecisionIn, user: dict = Depends(current_user)):
    try:
        return {"decision_id": decisions.decide(cid, user["username"], user["role"], body.action, body.amount, body.reason)}
    except decisions.DecisionError as e:
        raise HTTPException(422, str(e))


class Correction(BaseModel):
    field: str
    value: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=5, max_length=500)


@router.post("/claims/{cid}/correct")
def correct_field(cid: str, body: Correction, db: Session = Depends(get_db), user: dict = Depends(current_user)):
    """An officer corrects a misread field. The original reading is kept and the claim is re-adjudicated."""
    c = load(db, cid, ready=True)
    if c.source == "eval" or c.officer_status not in ("pending", "query"):
        raise HTTPException(409, "Fields can be corrected only on undecided claims")
    editable = {"patient_name", "admission_date", "discharge_date", "diagnosis", "hospital", "procedure"}
    if body.field not in editable:
        raise HTTPException(422, "This field cannot be edited")
    value = body.value.strip()
    if body.field.endswith("_date"):
        try:
            value = date.fromisoformat(value).isoformat()
        except ValueError:
            raise HTTPException(422, "Use the date format YYYY-MM-DD")
    x = json.loads(json.dumps(c.extraction))
    old = x["fields"].get(body.field)
    x["fields"][body.field] = {**(old or {"raw": "", "document_id": None, "document": None, "page": None, "box": None, "doc_type": None, "conflicts": [], "corroborated_by": 0}),
                               "value": value, "origin": "officer", "status": "officer_verified", "confidence": 1.0, "entered_by": user["username"],
                               "extracted_value": (old or {}).get("extracted_value", (old or {}).get("value"))}
    x["missing"] = [k for k in REQUIRED if k not in x["fields"]]
    audit.record("field_corrected", actor=user["username"], claim_id=cid, origin="officer", reason=body.reason,
                 old={body.field: (old or {}).get("value")}, new={body.field: value})
    db.expire_all()
    db.rollback()
    assess(cid, x, c.policy_snapshot)
    return {"ok": True}


class Network(BaseModel):
    in_network: bool


@router.post("/claims/{cid}/network")
def set_network(cid: str, body: Network, db: Session = Depends(get_db), user: dict = Depends(current_user)):
    """An officer says whether the claim's hospital is in Starr's network. It is kept for the hospital, and its other
    undecided claims under the same rule are calculated again."""
    c = load(db, cid, ready=True)
    if c.source == "eval" or c.officer_status not in ("pending", "query"):
        raise HTTPException(409, "This can be set only on undecided claims")
    if not c.adjudication.get("network", {}).get("used"):
        raise HTTPException(409, "The network rule applies to admissions from 1 January 2027")
    k = network.key_for(c.hospital)
    if not k:
        raise HTTPException(422, "Enter the hospital name first")
    old = network.lookup(db, c.hospital)
    network.save(db, c.hospital, body.in_network, user["username"])
    todo = [(o.id, o.extraction, o.policy_snapshot) for o in db.scalars(select(Claim).where(Claim.status == "ready", Claim.source != "eval", Claim.officer_status.in_(("pending", "query"))))
            if network.key_for(o.hospital) == k and (o.adjudication or {}).get("network", {}).get("used") and o.adjudication["network"]["in_network"] != body.in_network]
    hospital = c.hospital
    db.commit()
    audit.record("network_set", actor=user["username"], claim_id=cid, origin="officer", old={"in_network": old["in_network"] if old else None},
                 new={"hospital": hospital, "in_network": body.in_network, "recalculated": [t[0] for t in todo]})
    for t in todo:
        assess(*t)
    return {"recalculated": [t[0] for t in todo]}


class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=500)


@router.post("/claims/{cid}/assistant")
def ask(cid: str, body: Ask, db: Session = Depends(get_db), user: dict = Depends(current_user)):
    c = load(db, cid, ready=True)
    other = None
    for m in re.findall(r"[A-Za-z][A-Za-z0-9\-]*\d+", body.question):
        if m.upper() != cid.upper() and (o := db.get(Claim, m.upper())) and o.status == "ready":
            other = o
    out = assistant.answer(c, body.question, other)
    audit.record("assistant_question", actor=user["username"], claim_id=cid, origin="ai", new={"question": body.question, "engine": out["engine"]})
    return out


class Bulk(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    action: str = Field(pattern="^(assign|unassign|reprocess)$")
    officer: str | None = None


@router.post("/claims/bulk")
def bulk(body: Bulk, db: Session = Depends(get_db), user: dict = Depends(current_user)):
    officer = body.officer or user["username"]
    if body.action == "assign" and not db.scalar(select(User).where(User.username == officer)):
        raise HTTPException(422, "Unknown officer")
    done, skipped = [], []
    for c in db.scalars(select(Claim).where(Claim.id.in_(body.ids))):
        if body.action == "reprocess":
            if c.officer_status in ("approved", "partial", "rejected") or c.status in ("queued", "processing"):
                skipped.append(c.id)
                continue
        else:
            audit.record("assigned", actor=user["username"], claim_id=c.id, origin="officer", old={"assigned_to": c.assigned_to},
                         new={"assigned_to": officer if body.action == "assign" else None})
            c.assigned_to = officer if body.action == "assign" else None
        done.append(c.id)
    db.commit()
    if body.action == "reprocess":
        for i in done:
            audit.record("reprocess_requested", actor=user["username"], claim_id=i)
            enqueue(i, {"fresh_ocr": True})
    return {"done": done, "skipped": skipped}


@router.get("/officers")
def officers(db: Session = Depends(get_db)):
    return [{"username": u.username, "role": u.role} for u in db.scalars(select(User).order_by(User.username))]


# ---- documents -------------------------------------------------------------------------------------
@router.get("/documents/{did}/pages/{page}.jpg")
def page_image(did: int, page: int, w: int = Query(1300, ge=100, le=2000), db: Session = Depends(get_db)):
    import cv2
    d = db.get(Document, did)
    if not d or not 1 <= page <= d.page_count:
        raise HTTPException(404, "Page not found")
    w = 240 if w <= 300 else 1300
    s = get_settings()
    out = s.render_dir / f"{d.sha256}-{page}-{w}.jpg"
    if not out.exists():
        img = render_pages(s.files_dir / d.path, s.max_pages_per_file)[page - 1]
        k = w / img.shape[1]
        if k < 1:
            img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 82])
        tmp = out.with_suffix(f".{now().timestamp()}.part")
        tmp.write_bytes(buf.tobytes())
        tmp.replace(out)
    return FileResponse(out, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/documents/{did}/original")
def original(did: int, db: Session = Depends(get_db), user: dict = Depends(current_user)):
    d = db.get(Document, did)
    if not d:
        raise HTTPException(404, "Document not found")
    audit.record("document_downloaded", actor=user["username"], claim_id=d.claim_id, new={"document": d.filename})
    return FileResponse(get_settings().files_dir / d.path, media_type=d.mime, filename=d.filename)


@router.get("/documents/{did}/text")
def document_text(did: int, db: Session = Depends(get_db)):
    d = db.get(Document, did)
    if not d:
        raise HTTPException(404, "Document not found")
    return {"id": did, "filename": d.filename, "doc_type": d.doc_type, "pages": [
        {"page": p["page"], "skew": p["skew"], "lines": [{"text": ln["text"], "conf": ln["conf"], "box": ln["box"]} for ln in p["lines"]]} for p in d.ocr or []]}


@router.get("/documents")
def documents(q: str | None = None, doc_type: str | None = None, page: int = Query(1, ge=1), size: int = Query(24, ge=1, le=100), db: Session = Depends(get_db)):
    s = select(Document).join(Claim).where(Claim.source != "eval")
    if doc_type:
        s = s.where(Document.doc_type == doc_type)
    if q:
        like = f"%{q}%"
        s = s.where(or_(Document.filename.ilike(like), Document.claim_id.ilike(like), Claim.patient_name.ilike(like)))
    total = db.scalar(select(func.count()).select_from(s.subquery()))
    types = dict(db.execute(select(Document.doc_type, func.count()).join(Claim).where(Claim.source != "eval").group_by(Document.doc_type)).all())
    rows = db.scalars(s.order_by(Document.claim_id, Document.id).offset((page - 1) * size).limit(size)).all()
    return {"total": total, "types": {k or "pending": v for k, v in types.items()}, "items": [
        {"id": d.id, "claim_id": d.claim_id, "filename": d.filename, "doc_type": d.doc_type, "type_confidence": d.type_confidence, "page_count": d.page_count,
         "duplicate_of": d.duplicate_of, "size": d.size, "lines": sum(len(p["lines"]) for p in d.ocr or []),
         "ocr_confidence": round(sum(ln["conf"] for p in d.ocr for ln in p["lines"]) / max(1, sum(len(p["lines"]) for p in d.ocr)), 3) if d.ocr else None} for d in rows]}
