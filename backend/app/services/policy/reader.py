"""Second reader: a language model we host answers the medical question inside a clause, and nothing else.

Dates and amounts are left to the rules engine. In a first version the model was also given the dates; it agreed with the
rules on only 161 of 180 readings because it recognised the treatment but ignored how many months had passed.

An answer is kept only if its quote is word for word in the clause. It is compared with the rules engine's own reading
and a disagreement is shown to the officer. It cannot change an amount or a recommendation. It runs after a claim is
ready, so it never delays the result.
"""
import json
import logging
import queue
import re
import threading
from functools import lru_cache

from sqlalchemy import func, select

from ...core.config import get_settings
from ...core.db import session_scope
from ...models import Claim, Job
from .. import audit, llm
from ..adjudication.engine import EXCLUDED, is_accident, listed_condition
from ..extraction.text import squash
from .catalog import get_catalog

log = logging.getLogger("starr.reader")
QUESTIONS = {
    "3.1": "Is this diagnosis an injury?",
    "3.2": "Is this diagnosis or procedure one of the treatments named in the clause?",
    "5.2": "Is this treatment cosmetic, self-inflicted or outside India?",
}
SYSTEM = ('You answer one question about a hospital claim using one clause of a health insurance policy. Ignore dates and waiting times. '
          'Reply with JSON: ')
ANSWER, QUOTE = '"answer": "yes"|"no"|"unclear"', '"quote": "<one sentence of the clause, copied exactly>"'
# The order of the reply matters for a small model. Measured with scripts/reader_eval.py: matching a list works best when it
# answers straight away; the other two questions work best when it writes its comparison first.
ANSWER_FIRST = SYSTEM + "{" + f'{ANSWER}, {QUOTE}, "why": "<one short sentence>"' + "}"
REASON_FIRST = SYSTEM + "{" + f'{QUOTE}, "why": "<compare the diagnosis with the clause in one short sentence>", {ANSWER}' + "}"
VERSION = 4  # raise when the questions change: older readings are then done again
_todo: queue.Queue = queue.Queue()
_stop = threading.Event()
RETRY_SECONDS = 30
_thread: threading.Thread | None = None


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" .\"“”").lower()


def facts(x: dict) -> str | None:
    f = x["fields"]
    if "diagnosis" not in f:
        return None
    return f"Diagnosis: {f['diagnosis']['value']}." + (f" Procedure: {f['procedure']['value']}." if "procedure" in f else "")


def rules_view(plan, x: dict, clause: str) -> bool:
    """The rules engine's answer to the same question."""
    d, p = (x["fields"].get(k, {}).get("value") for k in ("diagnosis", "procedure"))
    return {"3.1": lambda: bool(is_accident(d)), "3.2": lambda: listed_condition(plan, d, p) is not None,
            "5.2": lambda: any(w in squash(d or "") + squash(p or "") for w in EXCLUDED)}[clause]()


@lru_cache(512)
def _cached(system: str, user: str, model: str) -> str:
    out = llm.chat(system, user, as_json=True, max_tokens=160)
    if out is None:
        raise ConnectionError("language model unreachable")  # raised, so that it is not remembered
    return out


def _ask(system: str, clause: str, text: str, fact: str) -> dict:
    raw = _cached(system, f"Clause {clause}: {text}\nClaim: {fact}\nQuestion: {QUESTIONS[clause]}", get_settings().llm_model)
    none = {"status": "no_answer", "answer": None, "quote": None, "why": None}
    try:
        d = json.loads(raw)
        says, quote = str(d.get("answer", "")).lower(), str(d.get("quote") or "")
    except (ValueError, AttributeError):
        return none
    if says not in ("yes", "no", "unclear"):
        return none
    if len(_norm(quote)) < 8 or _norm(quote) not in _norm(text):
        return {**none, "status": "quote_rejected"}  # it cited words the policy does not contain
    return {"status": "read", "answer": says, "quote": quote.strip(), "why": str(d.get("why") or "")[:300]}


def read_clause(clause: str, text: str, fact: str, rules: bool) -> dict:
    """A disagreement must hold when the model is asked again in the other order; otherwise the answer is "unclear".
    Officers would soon ignore warnings that come from one shaky answer. Raises ConnectionError if the model is unreachable."""
    first, second = (ANSWER_FIRST, REASON_FIRST) if clause == "3.2" else (REASON_FIRST, ANSWER_FIRST)
    r = _ask(first, clause, text, fact)
    against = "no" if rules else "yes"
    if r["answer"] == against and _ask(second, clause, text, fact)["answer"] != against:
        r = {**r, "answer": "unclear", "why": "Asked twice, the model gave different answers."}
    agrees = None if r["answer"] in (None, "unclear") else r["answer"] != against
    return {"clause": clause, "question": QUESTIONS[clause], "rules_answer": rules, **r, "agrees": agrees}


def review(cid: str) -> dict | None:
    """Read the clauses for one claim and store the answers next to the calculation."""
    with session_scope() as s:
        c = s.get(Claim, cid)
        if not c or c.status != "ready" or not c.adjudication:
            return None
        x, adj, member = c.extraction, c.adjudication, c.policy_snapshot
    fact = facts(x)
    if not fact:
        return None
    plan = get_catalog()[member["plan"]]
    out = {"version": VERSION, "model": get_settings().llm_model, "facts": fact, "items": {},
           "readings": [read_clause(cl, plan.clauses[cl].text, fact, rules_view(plan, x, cl)) for cl in QUESTIONS]}
    for ln in adj["lines"]:
        if ln["rule"] == "unrecognised_item":
            out["items"][ln["name"]] = llm.interpret_item(ln["name"], plan.clauses["5.1"].text)
    with session_scope() as s:
        c = s.get(Claim, cid, with_for_update=True)
        if c.status != "ready" or facts(c.extraction) != fact:
            return None  # the claim changed while the model was reading; the newer version is queued separately
        c.adjudication = {**c.adjudication, "ai_review": out}
    audit.record("clauses_read_by_model", claim_id=cid, origin="ai", new={"model": out["model"], "readings": [
        {k: r[k] for k in ("clause", "status", "answer", "rules_answer")} for r in out["readings"]]})
    return out


def submit(cid: str) -> None:
    if llm.enabled():
        _todo.put(cid)


def _busy() -> bool:
    with session_scope() as s:
        return bool(s.scalar(select(func.count()).select_from(Job).where(Job.state.in_(["queued", "running"]))))


def _loop():
    while not _stop.is_set():
        try:
            cid = _todo.get(timeout=1)
        except queue.Empty:
            continue
        while not _stop.is_set() and _busy():  # new claims go first
            _stop.wait(2)
        if _stop.is_set():
            return
        try:
            review(cid)
        except ConnectionError:
            log.warning("language model unreachable; clause reading for %s will be tried again", cid)
            _todo.put(cid)
            _stop.wait(RETRY_SECONDS)
        except Exception:
            log.exception("clause reading failed")


def start():
    global _thread
    if not llm.enabled():
        return
    with session_scope() as s:
        for c in s.scalars(select(Claim).where(Claim.status == "ready", Claim.source != "eval").order_by(Claim.received_at)):
            if c.adjudication and (c.adjudication.get("ai_review") or {}).get("version") != VERSION:
                _todo.put(c.id)
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="clause-reader", daemon=True)
    _thread.start()


def stop():
    _stop.set()
    if _thread:
        _thread.join(timeout=3)
