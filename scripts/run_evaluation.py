"""Compare processed claims with the gold set and write evals/results/latest.json and evals/results/latest.md.
Usage: python scripts/run_evaluation.py [label]      Uses the database in .env; claims must already be processed."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.api.ops import get_setting  # noqa: E402
from app.core.db import SessionLocal  # noqa: E402
from app.services import audit, evaluation  # noqa: E402

out = ROOT / "evals" / "results"  # ignored by git: cases contain patient names
out.mkdir(parents=True, exist_ok=True)
with SessionLocal() as db:
    r = evaluation.run(db, sys.argv[1] if len(sys.argv) > 1 else "Command line run", get_setting(db, "host_cost_per_hour_inr"))
    audit.record("evaluation_run", actor="command line", new={"run": r.id, "decision_accuracy": r.metrics["decision_accuracy"]})
    (out / "latest.json").write_text(json.dumps({"id": r.id, "label": r.label, "metrics": r.metrics, "cases": r.cases}, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    (out / "latest.md").write_text(evaluation.report_markdown(r), encoding="utf-8")
print((out / "latest.md").read_text(encoding="utf-8"))
