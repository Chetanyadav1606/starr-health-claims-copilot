"""Scores pipeline output against the gold set. Every gold claim counts: failed or missing ones score as wrong."""
import json
import statistics
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..models import Claim, EvalRun

FIELDS = ["patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed"]
LIMITATIONS = [
    "The gold set has 20 claims, so one wrong claim moves decision accuracy by 5 points.",
    "Gold covers approve, partial and query. It has no rejected claim, no duplicate bill and no identity mismatch; those paths are covered by unit tests, not by this score.",
    "For CLM016 gold gives a discharge date (2026-10-17) that is printed on no document; both documents say 2026-10-14. We report what is printed, so this field is scored as wrong.",
    "The 5% limit for incidental non-payables (approve or partial) was inferred from gold: approvals are at most 1.5%, partials start at 9.1%.",
    "Parser vocabulary and thresholds were developed while looking at these same documents, so expect lower scores on unseen hospital layouts.",
]


def gold() -> list[dict]:
    p = get_settings().dataset_dir / "gold_set_20.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def change_request() -> dict:
    return json.loads((Path(__file__).parent / "adjudication" / "change_request_eval.json").read_text(encoding="utf-8"))


def _pct(v, q):
    return round(statistics.quantiles(v, n=100, method="inclusive")[q - 1], 2) if len(v) > 1 else (v[0] if v else None)


def run(db: Session, label: str, host_cost_per_hour: float) -> EvalRun:
    cases, tp, fp, fn = [], dict.fromkeys(FIELDS, 0), dict.fromkeys(FIELDS, 0), dict.fromkeys(FIELDS, 0)
    stage: dict[str, list] = {}
    for g in gold():
        c = db.get(Claim, g["claim_id"])
        ready = bool(c and c.status == "ready")
        got = {k: c.extraction["fields"].get(k, {}).get("value") for k in FIELDS} if ready else dict.fromkeys(FIELDS)
        rows = []
        for k in FIELDS:
            ok = got[k] is not None and (got[k] == g[k] if not isinstance(g[k], (int, float)) else abs(got[k] - g[k]) < 0.5)
            tp[k] += ok
            fp[k] += got[k] is not None and not ok
            fn[k] += not ok
            rows.append({"field": k, "expected": g[k], "predicted": got[k], "ok": ok})
        dec, pay = (c.adjudication["decision"], c.adjudication["payable_amount"]) if ready else (None, None)
        clauses = c.adjudication["clauses"] if ready else []
        t = (c.timings or {}) if ready else {}
        for k, v in t.items():
            if isinstance(v, (int, float)):
                stage.setdefault(k, []).append(v)
        cases.append({"claim_id": g["claim_id"], "status": c.status if c else "not imported", "fields": rows,
                      "expected_decision": g["decision"], "decision": dec, "decision_ok": dec == g["decision"],
                      "expected_payable": g["payable_amount"], "payable": pay, "abs_error": abs((pay or 0) - g["payable_amount"]),
                      "expected_clauses": sorted(g["policy_clauses"]), "clauses": clauses, "clauses_ok": sorted(g["policy_clauses"]) == clauses,
                      "expected_reason": g["reason"], "seconds": t.get("total")})
    n = len(cases)

    def prf(a, b, c):
        p, r = a / (a + b) if a + b else 0.0, a / (a + c) if a + c else 0.0
        return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0}

    total = stage.get("total", [])
    mean_s = statistics.mean(total) if total else None
    metrics = {
        "claims": n, "processed": sum(c["status"] == "ready" for c in cases),
        "fields": {k: prf(tp[k], fp[k], fn[k]) for k in FIELDS}, "overall": prf(sum(tp.values()), sum(fp.values()), sum(fn.values())),
        "decision_accuracy": round(sum(c["decision_ok"] for c in cases) / n, 4) if n else None,
        "payable_mae": round(sum(c["abs_error"] for c in cases) / n, 2) if n else None,
        "payable_exact": sum(c["abs_error"] < 0.5 for c in cases),
        "clause_accuracy": round(sum(c["clauses_ok"] for c in cases) / n, 4) if n else None,
        "latency": {"mean": round(mean_s, 2) if mean_s else None, "p50": _pct(total, 50), "p95": _pct(total, 95),
                    "stages": {k: round(statistics.mean(v), 3) for k, v in stage.items() if k != "total"}},
        "latency_note": "The core-system lookup runs while pages are being read, so stage times add up to more than the total.",
        "cost_per_claim_inr": round(host_cost_per_hour * mean_s / 3600, 4) if mean_s else None,
        "cost_basis": f"Host cost of ₹{host_cost_per_hour}/hour (setting) x mean processing time of one claim. No paid model API is called.",
        "limitations": LIMITATIONS,
    }
    reads = [r for c in db.scalars(select(Claim).where(Claim.source != "eval", Claim.status == "ready"))
             for r in ((c.adjudication or {}).get("ai_review") or {}).get("readings", [])]
    if reads:
        said = [r for r in reads if r["agrees"] is not None]
        metrics["clause_reader"] = {"clauses_read": len(reads), "quote_verified": sum(r["status"] == "read" for r in reads),
                                    "agree_with_rules": sum(r["agrees"] for r in said), "gave_yes_or_no": len(said)}
    r = EvalRun(label=label, metrics=metrics, cases=cases)
    db.add(r)
    db.commit()
    return r


def report_markdown(r: EvalRun) -> str:
    m = r.metrics
    out = [f"# Evaluation report: {r.label}", "", f"Run {r.id}, {r.at:%Y-%m-%d %H:%M} UTC. {m['processed']} of {m['claims']} gold claims processed.", "",
           "| Metric | Value |", "|---|---|", f"| Decision accuracy | {m['decision_accuracy']:.1%} |", f"| Payable amount MAE | ₹{m['payable_mae']} |",
           f"| Payable exact | {m['payable_exact']}/{m['claims']} |", f"| Clause sets exact | {m['clause_accuracy']:.1%} |",
           f"| Field precision / recall / F1 | {m['overall']['precision']:.3f} / {m['overall']['recall']:.3f} / {m['overall']['f1']:.3f} |",
           f"| Latency mean / p50 / p95 | {m['latency']['mean']} / {m['latency']['p50']} / {m['latency']['p95']} s |",
           f"| Estimated cost per claim | ₹{m['cost_per_claim_inr']} |", "", m["cost_basis"], "",
           "| Field | Precision | Recall | F1 |", "|---|---|---|---|"]
    out += [f"| {k} | {v['precision']:.3f} | {v['recall']:.3f} | {v['f1']:.3f} |" for k, v in m["fields"].items()]
    out += ["", "| Stage | Mean seconds |", "|---|---|"] + [f"| {k} | {v} |" for k, v in m["latency"]["stages"].items()]
    if q := m.get("clause_reader"):
        out += ["", "## Language model as second reader of clauses", "", f"{q['clauses_read']} clause readings on all processed claims. Quote found word for word "
                f"in the policy: {q['quote_verified']}. Same yes or no as the rules engine: {q['agree_with_rules']} of {q['gave_yes_or_no']}. It never changes an amount."]
    out += ["", "## Mismatches", ""]
    bad = [f"- {c['claim_id']} {f['field']}: expected {f['expected']}, got {f['predicted']}" for c in r.cases for f in c["fields"] if not f["ok"]]
    bad += [f"- {c['claim_id']}: expected {c['expected_decision']} {c['expected_payable']}, got {c['decision']} {c['payable']}"
            for c in r.cases if not c["decision_ok"] or c["abs_error"] >= 0.5]
    return "\n".join(out + (bad or ["None."]) + ["", "## Limitations", ""] + [f"- {x}" for x in m["limitations"]]) + "\n"
