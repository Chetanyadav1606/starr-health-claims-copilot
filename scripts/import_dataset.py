"""Load the competition claims into the database and queue them for processing. The dataset folder is only read.
Usage: python scripts/import_dataset.py            (skips claims that already exist)
The server processes the queue; if it is already running it picks the claims up within a second."""
import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.config import get_settings  # noqa: E402
from app.core.db import SessionLocal  # noqa: E402
from app.main import migrate  # noqa: E402
from app.models import Claim, now  # noqa: E402
from app.services import audit  # noqa: E402
from app.workers.pipeline import attach  # noqa: E402
from app.workers.queue import enqueue  # noqa: E402

migrate()
base = get_settings().dataset_dir
start, added = now(), 0
for i, c in enumerate(json.loads((base / "claims_index.json").read_text(encoding="utf-8"))):
    cid = c["claim_id"]
    with SessionLocal() as s:
        if s.get(Claim, cid):
            continue
        # received in index order: duplicate detection compares against earlier claims only
        s.add(Claim(id=cid, policy_number=c["policy_number"], source="dataset", received_at=start + timedelta(milliseconds=i)))
        s.commit()
    bad = attach(cid, [(f, (base / "claims" / cid / f).read_bytes()) for f in c["files"]])
    audit.record("claim_created", claim_id=cid, new={"via": "dataset import", "files": c["files"], "rejected": bad})
    enqueue(cid)
    added += 1
print(f"{added} claims queued")
