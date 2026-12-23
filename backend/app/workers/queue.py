"""Database-backed job queue. The jobs table is the queue, so a restart loses nothing and there is no broker to run.

Claims are taken with an atomic UPDATE ... WHERE state='queued', which is safe with several worker
processes on PostgreSQL. Moving to Celery/Redis would only replace this file.
"""
import logging
import threading
import traceback
from datetime import timedelta

from sqlalchemy import select, update

from ..core.config import get_settings
from ..core.db import session_scope
from ..models import Claim, Job, now
from ..services import audit
from ..services.soap.client import SoapError
from .pipeline import ClaimError, process

log = logging.getLogger("starr.queue")
_stop, _wake = threading.Event(), threading.Event()
_threads: list[threading.Thread] = []


def enqueue(claim_id: str, payload: dict | None = None, priority: int = 5) -> int:
    with session_scope() as s:
        live = s.scalar(select(Job).where(Job.claim_id == claim_id, Job.state == "queued"))
        if live:  # already waiting: refresh what it will do instead of queueing twice
            live.payload, live.priority = {**live.payload, **(payload or {})}, min(live.priority, priority)
            jid = live.id
        else:
            j = Job(claim_id=claim_id, payload=payload or {}, priority=priority)
            s.add(j)
            s.flush()
            jid = j.id
        c = s.get(Claim, claim_id)
        c.status, c.stage, c.progress, c.error = "queued", "queued", 0, None
    _wake.set()
    return jid


def _take() -> tuple[int, str, dict, int] | None:
    with session_scope() as s:
        running = select(Job.claim_id).where(Job.state == "running")
        ids = s.scalars(select(Job.id).where(Job.state == "queued", Job.run_after <= now(), Job.claim_id.not_in(running))
                        .order_by(Job.priority, Job.id).limit(5)).all()
        for jid in ids:
            got = s.execute(update(Job).where(Job.id == jid, Job.state == "queued")
                            .values(state="running", started_at=now(), attempts=Job.attempts + 1)).rowcount
            if got:
                s.commit()
                j = s.get(Job, jid)
                s.refresh(j)
                return j.id, j.claim_id, j.payload, j.attempts
    return None


def _finish(jid: int, cid: str, attempts: int, err: Exception | None):
    limit = get_settings().max_job_attempts
    retry = err is not None and not isinstance(err, ClaimError) and attempts < limit
    if isinstance(err, SoapError):
        msg = f"Core system: {err.message}"
    elif isinstance(err, ClaimError):
        msg = str(err)
    else:
        msg = f"Processing error ({type(err).__name__})" if err else None
    with session_scope() as s:
        j, c = s.get(Job, jid), s.get(Claim, cid)
        j.error = msg
        if retry:
            j.state, j.run_after = "queued", now() + timedelta(seconds=5 * 2 ** (attempts - 1))
            c.status, c.stage, c.error = "queued", "retrying", msg
        else:
            j.state, j.finished_at = "failed" if err else "done", now()
            if err:
                c.status, c.stage, c.error = "failed", "failed", msg
    if err:
        audit.record("processing_retry" if retry else "processing_failed", claim_id=cid, new={"attempt": attempts, "error": msg})


def _loop():
    while not _stop.is_set():
        try:
            job = _take()
        except Exception:
            log.exception("queue read failed")
            job = None
        if not job:
            _wake.wait(1.0)
            _wake.clear()
            continue
        jid, cid, payload, attempts = job
        err = None
        try:
            process(cid, payload)
        except Exception as e:
            err = e
            if not isinstance(e, ClaimError):
                log.error("job %s failed: %s", jid, "".join(traceback.format_exception_only(e)).strip())
                log.debug("trace", exc_info=True)
        try:
            _finish(jid, cid, attempts, err)
        except Exception:
            log.exception("could not finish job %s", jid)


def start():
    with session_scope() as s:  # jobs interrupted by a restart go back in the queue
        for j in s.scalars(select(Job).where(Job.state == "running")):
            j.state = "queued"
            c = s.get(Claim, j.claim_id)
            if c:
                c.status, c.stage = "queued", "queued"
    _stop.clear()
    for i in range(get_settings().worker_threads):
        t = threading.Thread(target=_loop, name=f"worker-{i}", daemon=True)
        t.start()
        _threads.append(t)


def stop():
    _stop.set()
    _wake.set()
    for t in _threads:
        t.join(timeout=5)
    _threads.clear()


def alive() -> int:
    return sum(t.is_alive() for t in _threads)
