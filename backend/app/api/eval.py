"""Competition evaluation contract. Paths, field names and states must not change.

POST /api/eval/claims                 -> {"status_url": ...}
GET  /api/eval/claims/status/{id}     -> {"status": queued|processing|ready|failed, "result": {...}|null}

The endpoint is unauthenticated by contract, so its claims live under an EVAL- prefix: a public caller can
never overwrite a claim that officers are working on.
"""
import hashlib
import json
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db
from ..models import Claim, Document, Job
from ..services import audit
from ..services.adjudication.engine import jsonable, rules_for
from ..services.extraction.merge import as_date
from ..services.fraud.checks import blocking
from ..workers.queue import enqueue

router = APIRouter(prefix="/api/eval", tags=["evaluation contract"])
PREFIX = "EVAL-"
MAX_WAITING = 300


class EvalClaim(BaseModel):
    claim_id: str = Field(min_length=1, max_length=64)
    policy_number: str = Field(min_length=1, max_length=64)
    files: list[str] = Field(max_length=100)
    network: bool = True


def _enabled():
    if not get_settings().eval_api_enabled:
        raise HTTPException(404, "Not found")


@router.post("/claims", dependencies=[Depends(_enabled)])
def submit(body: EvalClaim, db: Session = Depends(get_db)):
    s = get_settings()
    if len(body.files) > s.max_files_per_claim:
        raise HTTPException(422, f"At most {s.max_files_per_claim} files per claim")
    out = {"status_url": f"/api/eval/claims/status/{quote(body.claim_id, safe='')}"}
    cid = PREFIX + body.claim_id
    # signed URLs change their query string on every request, so identity ignores it
    key = hashlib.sha256(json.dumps([body.policy_number, body.network, sorted(u.split("?")[0] for u in body.files)]).encode()).hexdigest()
    claim = db.get(Claim, cid)
    if claim and claim.payload_hash == key and (claim.status in ("queued", "processing") or claim.status == "ready" and _current(claim)):
        return out  # repeated request: same work, same answer
    waiting = db.scalar(select(func.count()).select_from(Job).where(Job.state == "queued"))
    if waiting >= MAX_WAITING:
        raise HTTPException(429, "Queue is full, retry later", headers={"Retry-After": "60"})
    if not claim:
        claim = Claim(id=cid, policy_number=body.policy_number, source="eval")
        db.add(claim)
    claim.policy_number, claim.payload_hash, claim.status, claim.stage = body.policy_number, key, "queued", "queued"
    claim.extraction = {**(claim.extraction or {}), "network": body.network}  # is the hospital in Starr's network
    db.commit()
    urls = [u for u in body.files if "://" in u]
    if not urls:  # plain names instead of addresses: files this server already holds for the claim
        held = {d.filename: d for d in db.scalars(select(Document).where(Document.claim_id == body.claim_id))}
        for d in list(claim.documents):
            db.delete(d)
        for u in body.files:
            d = held.get(u)
            if d:
                db.add(Document(claim_id=cid, filename=d.filename, sha256=d.sha256, path=d.path, mime=d.mime, size=d.size, page_count=d.page_count))
        db.commit()
    audit.record("claim_received", claim_id=cid, new={"via": "evaluation API", "files": len(body.files), "network": body.network})
    enqueue(cid, {"urls": urls, "network": body.network}, priority=1)
    return out


@router.get("/claims/status/{claim_id:path}", dependencies=[Depends(_enabled)])
def status(claim_id: str, db: Session = Depends(get_db)):
    c = db.get(Claim, PREFIX + claim_id)
    if not c:
        raise HTTPException(404, "Unknown claim_id")
    if c.status != "ready":
        return {"status": c.status, "result": None}
    f = c.extraction["fields"]
    keys = ("patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed")
    return {"status": "ready", "result": {
        "decision": c.adjudication["decision"],
        "payable_amount": c.adjudication["payable_amount"],
        "fields": {k: _num(f[k]["value"]) if k in f else None for k in keys},
        "fraud_flags": blocking([{"flag": x.flag, "category": x.category} for x in c.flags]),
        "claim_type": "daycare" if c.adjudication["claim_type"] == "daycare" else "inpatient",
    }}


def _current(c: Claim) -> bool:
    """Was it calculated with the rule set for its admission date? False only after a rule change."""
    return c.adjudication["rules_version"] == rules_for(as_date(c.extraction["fields"].get("admission_date")))["version"]


def _num(v):
    return int(v) if isinstance(v, float) and v.is_integer() else jsonable(v)
