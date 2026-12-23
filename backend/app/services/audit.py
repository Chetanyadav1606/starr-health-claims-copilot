"""Append-only audit trail with a hash chain: changing or deleting any row breaks verification after it."""
import hashlib
import json
import threading

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..core.db import engine
from ..models import AuditEvent, now

_lock = threading.Lock()
GENESIS = "0" * 64


def _digest(prev: str, at, actor, claim_id, action, origin, old, new, reason) -> str:
    body = json.dumps([prev, at.isoformat(), actor, claim_id, action, origin, old, new, reason], sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()


def record(action: str, *, actor="system", claim_id=None, origin="system", old=None, new=None, reason=None) -> None:
    """Commits in its own transaction: an audit row survives even if the caller later rolls back."""
    old = json.loads(json.dumps(old, default=str)) if old is not None else None
    new = json.loads(json.dumps(new, default=str)) if new is not None else None
    with _lock, Session(engine) as s:
        if engine.dialect.name == "postgresql":
            s.execute(text("SELECT pg_advisory_xact_lock(7203)"))
        prev = s.scalar(select(AuditEvent.hash).order_by(AuditEvent.id.desc()).limit(1)) or GENESIS
        at = now()
        s.add(AuditEvent(at=at, actor=actor, claim_id=claim_id, action=action, origin=origin, old=old, new=new, reason=reason,
                         prev_hash=prev, hash=_digest(prev, at, actor, claim_id, action, origin, old, new, reason)))
        s.commit()


def verify_chain(db: Session) -> dict:
    prev, n = GENESIS, 0
    for e in db.scalars(select(AuditEvent).order_by(AuditEvent.id)):
        if e.prev_hash != prev or e.hash != _digest(prev, e.at, e.actor, e.claim_id, e.action, e.origin, e.old, e.new, e.reason):
            return {"intact": False, "checked": n, "broken_at": e.id}
        prev, n = e.hash, n + 1
    return {"intact": True, "checked": n, "broken_at": None}
