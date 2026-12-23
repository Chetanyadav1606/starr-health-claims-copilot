"""Optional language model, reached over an OpenAI-compatible endpoint that WE host (Ollama or vLLM).

It is never on the path of a payable amount. It has two jobs: suggest how to read a bill item the policy does not
name, and phrase answers to officer questions. Output is discarded when it contains a number or clause
that is not in the facts it was given.
"""
import json
import re

import requests

from ..core.config import get_settings


def enabled() -> bool:
    s = get_settings()
    return bool(s.llm_base_url and s.llm_model)


def chat(system: str, user: str, as_json=False, max_tokens=350) -> str | None:
    if not enabled():
        return None
    s = get_settings()
    try:
        r = requests.post(f"{s.llm_base_url.rstrip('/')}/v1/chat/completions", timeout=s.llm_timeout, json={
            "model": s.llm_model, "temperature": 0, "max_tokens": max_tokens,
            **({"response_format": {"type": "json_object"}} if as_json else {}),
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except (requests.RequestException, KeyError, ValueError):
        return None


def _numbers(s: str) -> set[str]:
    return {n.replace(",", "").rstrip(".").removesuffix(".00").removesuffix(".0") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s)}


def grounded(answer: str, facts: str) -> bool:
    """Every number, clause reference and date in the answer must occur in the facts."""
    return _numbers(answer) <= _numbers(facts)


def interpret_item(item: str, clause_text: str) -> dict | None:
    """Suggest whether an unrecognised bill item falls under clause 5.1. Advice for an officer, nothing more."""
    out = chat("You classify a hospital bill item against one policy clause. Reply with JSON: "
               '{"match": true|false, "matched_term": "<exact words from the clause or empty>", "why": "<one sentence>"}',
               f"Clause: {clause_text}\nBill item: {item}", as_json=True, max_tokens=120)
    try:
        d = json.loads(out or "")
        term = str(d.get("matched_term") or "")
        if d.get("match") and term.lower() not in clause_text.lower():
            return None  # it quoted words the clause does not contain
        return {"suggests_non_payable": bool(d.get("match")), "matched_term": term, "why": str(d.get("why", ""))[:300]}
    except (ValueError, AttributeError):
        return None
