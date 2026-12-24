"""Officer decisions and their delivery to the core system.

A decision is saved first, then delivered by a background thread. The RequestId is fixed when the decision
is saved, so any number of retries, including after a crash mid-call, yields one submission in the core.
"""
import logging
import threading
import uuid

from sqlalchemy import select

from ..core.db import session_scope
from ..models import Claim, Decision
from ..workers.pipeline import _trace
from . import audit
from .soap.client import SoapClient, SoapError

log = logging.getLogger("starr.decisions")
client = SoapClient(on_trace=_trace)
_wake, _stop = threading.Event(), threading.Event()
_thread: threading.Thread | None = None
STATUS = {"approve": "approved", "partial": "partial", "reject": "rejected", "query": "query"}


class DecisionError(ValueError):
    pass


def decide(cid: str, officer: str, role: str, action: str, amount: float | None, reason: str | None) -> int:
    reason = (reason or "").strip()
    with session_scope() as s:
        c = s.get(Claim, cid, with_for_update=True)
        if not c or c.status != "ready":
            raise DecisionError("The claim is not ready for a decision")
        if c.source == "eval":
            raise DecisionError("This is an evaluation copy; decisions are recorded on real claims only")
        if c.officer_status in ("approved", "partial", "rejected") and role != "supervisor":
            raise DecisionError("This claim is already decided. A supervisor can reopen it with a new decision.")
        rec, rec_amt = c.recommendation, c.payable_amount or 0
        if action in ("reject", "query"):
            amount = 0.0
        elif action == "approve":
            amount = rec_amt if amount is None else amount
        net = (c.adjudication or {}).get("network", {})
        if action in ("approve", "partial") and net.get("used") and net["in_network"] is None:
            raise DecisionError("First set whether the hospital is in Starr's network. The co-payment depends on it.")
        if amount is None:
            raise DecisionError("Enter the amount to pay")
        if amount < 0 or amount > (c.total_billed or 0):
            raise DecisionError("The amount must be between zero and the billed amount")
        if action in ("approve", "partial") and amount == 0:
            raise DecisionError("To pay nothing, reject the claim")
        override = action != rec or (action in ("approve", "partial") and abs(amount - rec_amt) > 0.5)
        if (override or action in ("reject", "query")) and len(reason) < 10:
            raise DecisionError("Give a reason of at least 10 characters" + (" for overriding the recommendation" if override else ""))
        old = {"officer_status": c.officer_status, "final_amount": c.final_amount}
        d = Decision(claim_id=cid, officer=officer, action=action, amount=amount, is_override=override, reason=reason or None,
                     recommended=rec, recommended_amount=rec_amt, request_id=f"SI-{uuid.uuid4().hex}")
        s.add(d)
        s.flush()
        c.officer_status, c.final_amount, c.decided_at = STATUS[action], amount, d.created_at
        c.assigned_to = c.assigned_to or officer
        did, rid = d.id, d.request_id
    audit.record("override" if override else "officer_decision", actor=officer, claim_id=cid, origin="officer", old=old, reason=reason or None,
                 new={"action": action, "amount": amount, "recommended": rec, "recommended_amount": rec_amt, "request_id": rid})
    _wake.set()
    return did


def _remark(c: Claim) -> str:
    return ("Day-care claim. " if c.claim_type == "daycare" else "") + "Payable as per policy"


def deliver(did: int) -> None:
    with session_scope() as s:
        d = s.get(Decision, did)
        if d.soap_state == "confirmed":
            return
        d.soap_state, d.soap_attempts = "sending", d.soap_attempts + 1
        args = (d.claim_id, d.action, int(d.amount) if float(d.amount).is_integer() else d.amount, (d.reason or _remark(s.get(Claim, d.claim_id)))[:250], d.request_id)
    cid = args[0]
    try:
        r = client.submit_decision(*args)
        ref = r.get("ReferenceNumber")
        if not ref:
            raise SoapError("NO_REFERENCE", "The core answered without a reference number")
    except SoapError as e:
        with session_scope() as s:
            d = s.get(Decision, did)
            d.soap_state, d.soap_error = "failed", str(e)
        audit.record("core_submission_failed", claim_id=cid, new={"error": str(e), "request_id": args[4]})
        return
    with session_scope() as s:
        d = s.get(Decision, did)
        d.soap_state, d.soap_reference, d.soap_status, d.soap_error = "confirmed", ref, r.get("Status"), None
    audit.record("core_submission_confirmed", claim_id=cid, new={"reference": ref, "status": r.get("Status"), "request_id": args[4]})


def reconcile(did: int) -> dict:
    """Ask the core what it holds for the claim and compare it with what we sent."""
    with session_scope() as s:
        d = s.get(Decision, did)
        cid, ref, amount = d.claim_id, d.soap_reference, float(d.amount)
    r = client.get_claim_status(cid)
    core_amt = float(r.get("PayableAmount") or 0)
    ok = r.get("ReferenceNumber") == ref and abs(core_amt - amount) < 0.5
    detail = {"core_status": r.get("Status"), "core_reference": r.get("ReferenceNumber"), "core_amount": core_amt, "our_reference": ref, "our_amount": amount}
    with session_scope() as s:
        d = s.get(Decision, did)
        d.reconciled, d.reconcile_detail = "matched" if ok else "mismatch", detail
    audit.record("reconciled", claim_id=cid, new={"result": "matched" if ok else "mismatch", **detail})
    return {"result": "matched" if ok else "mismatch", **detail}


def retry(did: int):
    with session_scope() as s:
        d = s.get(Decision, did)
        if not d or d.soap_state == "confirmed":
            raise DecisionError("Nothing to retry")
        d.soap_state = "pending"
    _wake.set()


def _loop():
    while not _stop.is_set():
        with session_scope() as s:
            did = s.scalar(select(Decision.id).where(Decision.soap_state == "pending").order_by(Decision.id).limit(1))
        if did is None:
            _wake.wait(2)
            _wake.clear()
            continue
        try:
            deliver(did)
        except Exception:
            log.exception("delivery of decision %s failed", did)
            with session_scope() as s:
                s.get(Decision, did).soap_state = "failed"


def start():
    global _thread
    with session_scope() as s:
        for d in s.scalars(select(Decision).where(Decision.soap_state == "sending")):
            d.soap_state = "pending"
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="soap-delivery", daemon=True)
    _thread.start()


def stop():
    _stop.set()
    _wake.set()
    if _thread:
        _thread.join(timeout=5)
