import shutil
import statistics
from collections import Counter, defaultdict
from datetime import timedelta

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from ..core.config import get_settings
from ..core.db import engine, get_db
from ..core.security import current_user, supervisor
from ..models import AuditEvent, Claim, Decision, EvalRun, FraudFlag, Job, Setting, SoapEvent, now
from ..services import audit, decisions, evaluation, llm, network
from ..services.adjudication.engine import load_rules
from ..services.policy.catalog import get_catalog, plan_to_dict, search_clauses
from ..services.soap.client import SoapError
from ..workers import pipeline, queue
from .claims import attention, decision_row, row

router = APIRouter(prefix="/api", tags=["operations"], dependencies=[Depends(current_user)])
REAL = Claim.source != "eval"


# ---- dashboard + analytics -------------------------------------------------------------------------
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    cs = db.scalars(select(Claim).where(REAL).options(selectinload(Claim.flags))).all()
    ready = [c for c in cs if c.status == "ready"]
    finished = [c for c in cs if c.status in ("ready", "failed")]
    secs = [c.timings["total"] for c in ready if c.timings and "total" in c.timings]
    decided = [c for c in cs if c.decided_at]
    hourly = Counter(c.processed_at.strftime("%Y-%m-%dT%H:00:00Z") for c in ready if c.processed_at)
    flags = [f for c in cs for f in c.flags]
    work = defaultdict(lambda: {"open": 0, "decided": 0})
    for c in cs:
        if c.assigned_to:
            work[c.assigned_to]["decided" if c.decided_at else "open"] += 1
    att = db.scalars(attention(select(Claim).where(REAL)).options(selectinload(Claim.flags)).order_by(Claim.received_at).limit(8)).all()
    need = db.scalar(select(func.count()).select_from(attention(select(Claim.id).where(REAL)).subquery()))
    return {
        "counts": {"total": len(cs), "pending": sum(c.officer_status == "pending" and c.status == "ready" for c in cs),
                   "processing": sum(c.status in ("queued", "processing") for c in cs), "failed": sum(c.status == "failed" for c in cs),
                   **{k: sum(c.officer_status == k for c in cs) for k in ("approved", "partial", "rejected", "query")},
                   "attention": need, "fraud_alerts": sum(f.verification == "open" for f in flags),
                   "eval_submissions": db.scalar(select(func.count()).select_from(Claim).where(Claim.source == "eval"))},
        "processing_seconds": {"mean": round(statistics.mean(secs), 1), "median": round(statistics.median(secs), 1)} if secs else None,
        "turnaround_hours": round(statistics.mean((c.decided_at - c.received_at).total_seconds() / 3600 for c in decided), 2) if decided else None,
        "success_rate": round(len(ready) / len(finished), 4) if finished else None,
        "money": {"billed": sum(c.total_billed or 0 for c in ready), "payable": sum(c.payable_amount or 0 for c in ready)},
        "recommendations": Counter(c.recommendation for c in ready), "stages": Counter(c.stage for c in cs if c.status != "ready"),
        "throughput": [{"hour": k, "claims": v} for k, v in sorted(hourly.items())[-24:]],
        "risk": {"high": sum(any(f.severity == "high" for f in c.flags) for c in ready), "medium": sum(bool(c.flags) and not any(f.severity == "high" for f in c.flags) for c in ready),
                 "review": sum(not c.flags and bool(c.adjudication.get("needs_review")) for c in ready),
                 "clear": sum(not c.flags and not c.adjudication.get("needs_review") for c in ready)},
        "flag_types": Counter(f.flag for f in flags), "workload": [{"officer": k, **v} for k, v in sorted(work.items())],
        "attention": [row(c) for c in att],
        "activity": [{"id": e.id, "at": e.at, "actor": e.actor, "claim_id": e.claim_id, "action": e.action, "new": e.new}
                     for e in db.scalars(select(AuditEvent).where(AuditEvent.action.not_in(["login", "login_failed"])).order_by(AuditEvent.id.desc()).limit(12))],
    }


@router.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    cs = db.scalars(select(Claim).where(REAL, Claim.status == "ready")).all()

    def group(key):
        g = defaultdict(lambda: {"claims": 0, "billed": 0.0, "payable": 0.0})
        for c in cs:
            r = g[getattr(c, key) or "unknown"]
            r["claims"] += 1; r["billed"] += c.total_billed or 0; r["payable"] += c.payable_amount or 0
        return sorted(({"name": k, **v} for k, v in g.items()), key=lambda r: -r["billed"])

    ded, clause = defaultdict(float), Counter()
    for c in cs:
        for st in c.adjudication["steps"]:
            ded[st["title"].split(" for ")[0] if st["code"] == "not_payable" else st["title"].split(" 1")[0].split(" 2")[0]] += st["deduction"]
        clause.update(c.adjudication["clauses"])
    ds = db.scalars(select(Decision)).all()
    return {"by_plan": group("plan"), "by_hospital": group("hospital"), "by_diagnosis": group("diagnosis"), "by_type": group("claim_type"),
            "deductions": [{"name": k, "amount": v} for k, v in sorted(ded.items(), key=lambda kv: -kv[1])],
            "clauses": [{"clause": k, "claims": v} for k, v in sorted(clause.items())],
            "decisions": {"total": len(ds), "overrides": sum(d.is_override for d in ds),
                          "override_impact": sum(d.amount - (d.recommended_amount or 0) for d in ds if d.is_override and d.action in ("approve", "partial"))}}


# ---- policy ------------------------------------------------------------------------------------------
@router.get("/policies")
def policies():
    return [plan_to_dict(p) for p in get_catalog().values()]


@router.get("/policies/search")
def policy_search(q: str = Query(min_length=1, max_length=200), plan: str | None = None):
    return search_clauses(q, plan, 30)


@router.get("/policies/{plan}/page/{page}.png")
def policy_page(plan: str, page: int):
    p = get_catalog().get(plan)
    if not p:
        raise HTTPException(404, "Unknown plan")
    with pymupdf.open(get_settings().policy_dir / p.document) as d:
        if not 1 <= page <= d.page_count:
            raise HTTPException(404, "Page not found")
        return Response(d[page - 1].get_pixmap(dpi=130).tobytes("png"), media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/policies/{plan}/clause/{clause}/claims")
def clause_claims(plan: str, clause: str, db: Session = Depends(get_db)):
    cs = db.scalars(select(Claim).where(REAL, Claim.plan == plan, Claim.status == "ready").order_by(Claim.id))
    return [{"id": c.id, "patient_name": c.patient_name, "deduction": sum(s["deduction"] for s in c.adjudication["steps"] if s["clause"] == clause), "payable_amount": c.payable_amount}
            for c in cs if clause in c.adjudication["clauses"]]


# ---- fraud ---------------------------------------------------------------------------------------------
@router.get("/fraud")
def fraud(flag: str | None = None, verification: str | None = None, db: Session = Depends(get_db)):
    s = select(FraudFlag).join(Claim).where(REAL).options(selectinload(FraudFlag.claim)).order_by(FraudFlag.claim_id)
    every = db.scalars(s).all()
    fs = [f for f in every if (not flag or f.flag == flag) and (not verification or f.verification == verification)]
    nodes, links = {}, []

    def node(i, kind, label):
        nodes[i] = {"id": i, "kind": kind, "label": label}
    for f in every:
        if f.related_claims:
            for cid in [f.claim_id, *f.related_claims]:
                c = db.get(Claim, cid)
                if not c:
                    continue
                node(cid, "claim", cid)
                for kind, val in (("patient", c.patient_name), ("bill", c.bill_no), ("hospital", c.hospital)):
                    if val:
                        node(f"{kind}:{val}", kind, val)
                        links.append({"source": cid, "target": f"{kind}:{val}"})
    uniq = {(ln["source"], ln["target"]): ln for ln in links}
    return {"items": [{"id": f.id, "claim_id": f.claim_id, "patient_name": f.claim.patient_name, "hospital": f.claim.hospital, "total_billed": f.claim.total_billed,
                       "payable_amount": f.claim.payable_amount, "flag": f.flag, "severity": f.severity, "category": f.category, "explanation": f.explanation,
                       "evidence": f.evidence, "related_claims": f.related_claims, "verification": f.verification, "verified_by": f.verified_by, "note": f.note,
                       "created_at": f.created_at} for f in fs],
            "counts": Counter(f.flag for f in every), "open": sum(f.verification == "open" for f in every),
            "exposure": sum({f.claim_id: f.claim.payable_amount or 0 for f in every if f.verification != "dismissed"}.values()),
            "graph": {"nodes": list(nodes.values()), "links": list(uniq.values())}}


class Verify(BaseModel):
    verification: str = Field(pattern="^(open|confirmed|dismissed)$")
    note: str = Field(min_length=5, max_length=1000)


@router.post("/fraud/{fid}/verify")
def verify_flag(fid: int, body: Verify, db: Session = Depends(get_db), user: dict = Depends(current_user)):
    f = db.get(FraudFlag, fid)
    if not f:
        raise HTTPException(404, "Alert not found")
    old = f.verification
    f.verification, f.note, f.verified_by = body.verification, body.note, user["username"]
    cid, flag = f.claim_id, f.flag
    db.commit()
    audit.record("fraud_flag_reviewed", actor=user["username"], claim_id=cid, origin="officer", old={"verification": old},
                 new={"flag": flag, "verification": body.verification}, reason=body.note)
    return {"ok": True}


# ---- SOAP ------------------------------------------------------------------------------------------------
@router.get("/soap")
def soap(operation: str | None = None, outcome: str | None = None, page: int = Query(1, ge=1), size: int = Query(30, ge=1, le=100), db: Session = Depends(get_db)):
    s = select(SoapEvent)
    if operation:
        s = s.where(SoapEvent.operation == operation)
    if outcome:
        s = s.where(SoapEvent.outcome == "ok" if outcome == "ok" else SoapEvent.outcome != "ok")
    stats = db.execute(select(SoapEvent.operation, SoapEvent.outcome, func.count(), func.avg(SoapEvent.latency_ms)).group_by(SoapEvent.operation, SoapEvent.outcome)).all()
    return {"total": db.scalar(select(func.count()).select_from(s.subquery())),
            "events": [{k: getattr(e, k) for k in ("id", "at", "operation", "claim_id", "attempt", "outcome", "http_status", "latency_ms", "request", "response")}
                       for e in db.scalars(s.order_by(SoapEvent.id.desc()).offset((page - 1) * size).limit(size))],
            "stats": [{"operation": o, "outcome": r, "count": n, "avg_ms": round(float(a))} for o, r, n, a in stats],
            "retries": db.scalar(select(func.count()).select_from(SoapEvent).where(SoapEvent.attempt > 1)),
            "sessions": {"lookup": pipeline.soap.session_info(), "submission": decisions.client.session_info()},
            "submissions": [decision_row(d) for d in db.scalars(select(Decision).order_by(Decision.id.desc()).limit(100))]}


@router.post("/soap/test")
def soap_test(user: dict = Depends(current_user)):
    try:
        with decisions.client._lock:
            decisions.client._login()
    except SoapError as e:
        raise HTTPException(502, str(e))
    audit.record("core_login_test", actor=user["username"])
    return decisions.client.session_info()


@router.post("/soap/submissions/{did}/retry")
def soap_retry(did: int, user: dict = Depends(current_user)):
    try:
        decisions.retry(did)
    except decisions.DecisionError as e:
        raise HTTPException(409, str(e))
    audit.record("core_submission_retry", actor=user["username"], new={"decision_id": did})
    return {"ok": True}


@router.post("/soap/submissions/{did}/reconcile")
def soap_reconcile(did: int, db: Session = Depends(get_db)):
    d = db.get(Decision, did)
    if not d or d.soap_state != "confirmed":
        raise HTTPException(409, "Only confirmed submissions can be reconciled")
    db.rollback()
    try:
        return decisions.reconcile(did)
    except SoapError as e:
        raise HTTPException(502, str(e))


# ---- audit -------------------------------------------------------------------------------------------------
@router.get("/audit")
def audit_log(claim_id: str | None = None, action: str | None = None, actor: str | None = None, origin: str | None = None,
              page: int = Query(1, ge=1), size: int = Query(40, ge=1, le=200), db: Session = Depends(get_db)):
    s = select(AuditEvent)
    for col, v in ((AuditEvent.action, action), (AuditEvent.actor, actor), (AuditEvent.origin, origin)):
        if v:
            s = s.where(col == v)
    if claim_id:
        s = s.where(AuditEvent.claim_id.ilike(f"%{claim_id}%"))
    return {"total": db.scalar(select(func.count()).select_from(s.subquery())), "actions": db.scalars(select(AuditEvent.action).distinct().order_by(AuditEvent.action)).all(),
            "items": [{k: getattr(e, k) for k in ("id", "at", "actor", "claim_id", "action", "origin", "old", "new", "reason", "hash")}
                      for e in db.scalars(s.order_by(AuditEvent.id.desc()).offset((page - 1) * size).limit(size))]}


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db)):
    return audit.verify_chain(db)


# ---- evaluation centre ----------------------------------------------------------------------------------------
@router.get("/evaluation")
def eval_runs(db: Session = Depends(get_db)):
    return {"gold_available": bool(evaluation.gold()), "runs": [{"id": r.id, "at": r.at, "label": r.label, "metrics": r.metrics}
                                                                for r in db.scalars(select(EvalRun).order_by(EvalRun.id.desc()).limit(30))]}


class RunIn(BaseModel):
    label: str = Field("Manual run", max_length=100)


@router.post("/evaluation")
def eval_run(body: RunIn, db: Session = Depends(get_db), user: dict = Depends(current_user)):
    if not evaluation.gold():
        raise HTTPException(409, "gold_set_20.json is not on this server")
    r = evaluation.run(db, body.label, get_setting(db, "host_cost_per_hour_inr"))
    audit.record("evaluation_run", actor=user["username"], new={"run": r.id, "decision_accuracy": r.metrics["decision_accuracy"]})
    return {"id": r.id}


@router.get("/evaluation/change-request")
def eval_change_request():
    """Saved result of scripts/change_request_eval.py: made-up claims, before and after the rules of January 2027."""
    return evaluation.change_request()


@router.get("/evaluation/{rid}")
def eval_get(rid: int, format: str = "json", db: Session = Depends(get_db)):
    r = db.get(EvalRun, rid)
    if not r:
        raise HTTPException(404, "Run not found")
    if format == "md":
        return Response(evaluation.report_markdown(r), media_type="text/markdown", headers={"Content-Disposition": f"attachment; filename=evaluation-{rid}.md"})
    return {"id": r.id, "at": r.at, "label": r.label, "metrics": r.metrics, "cases": r.cases}


# ---- settings ----------------------------------------------------------------------------------------------------
DEFAULTS = {"host_cost_per_hour_inr": 8.0}


def get_setting(db: Session, key: str):
    s = db.get(Setting, key)
    return s.value["v"] if s else DEFAULTS[key]


@router.get("/settings")
def settings(db: Session = Depends(get_db)):
    s = get_settings()
    return {"editable": {k: get_setting(db, k) for k in DEFAULTS},
            "runtime": {"environment": s.env, "database": engine.dialect.name, "core_url": s.soap_url, "core_credentials_set": pipeline.soap.configured,
                        "evaluation_endpoint": s.eval_api_enabled, "worker_threads": s.worker_threads, "ocr_engine": "PaddleOCR models on ONNX Runtime, in-process",
                        "language_model": s.llm_model if llm.enabled() else None, "language_model_host": s.llm_base_url if llm.enabled() else None, "max_file_mb": s.max_file_mb},
            "rules": load_rules(), "hospitals": network.register(db)}


class SettingIn(BaseModel):
    host_cost_per_hour_inr: float = Field(ge=0, le=100000)


@router.put("/settings")
def put_settings(body: SettingIn, db: Session = Depends(get_db), user: dict = Depends(supervisor)):
    for k, v in body.model_dump().items():
        old = get_setting(db, k)
        db.merge(Setting(key=k, value={"v": v}))
        audit.record("setting_changed", actor=user["username"], old={k: old}, new={k: v})
    db.commit()
    return {"ok": True}


# ---- system health ---------------------------------------------------------------------------------------------------
@router.get("/system")
def system(db: Session = Depends(get_db)):
    s = get_settings()
    jobs = dict(db.execute(select(Job.state, func.count()).group_by(Job.state)).all())
    disk = shutil.disk_usage(s.data_dir)
    last = db.scalar(select(SoapEvent).order_by(SoapEvent.id.desc()).limit(1))
    since = now() - timedelta(hours=24)
    try:
        db.execute(text("select 1"))
        db_ok = True
    except Exception:
        db_ok = False
    stage = defaultdict(list)
    for t in db.scalars(select(Claim.timings).where(Claim.status == "ready").order_by(Claim.processed_at.desc()).limit(100)):
        for k, v in (t or {}).items():
            if isinstance(v, (int, float)) and k != "total":
                stage[k].append(v)
    return {"database": {"ok": db_ok, "engine": engine.dialect.name}, "workers": {"alive": queue.alive(), "configured": s.worker_threads}, "jobs": jobs,
            "disk_free_gb": round(disk.free / 1e9, 1), "language_model": {"enabled": llm.enabled(), "model": s.llm_model or None},
            "core": {"configured": pipeline.soap.configured, "last_call": last.at if last else None, "last_outcome": last.outcome if last else None,
                     "calls_24h": db.scalar(select(func.count()).select_from(SoapEvent).where(SoapEvent.at > since)),
                     "faults_24h": db.scalar(select(func.count()).select_from(SoapEvent).where(SoapEvent.at > since, SoapEvent.outcome != "ok"))},
            "stage_seconds": {k: round(statistics.mean(v), 2) for k, v in stage.items()},
            "recent_jobs": [{k: getattr(j, k) for k in ("id", "claim_id", "state", "attempts", "error", "created_at", "started_at", "finished_at")}
                            for j in db.scalars(select(Job).order_by(Job.id.desc()).limit(40))]}
