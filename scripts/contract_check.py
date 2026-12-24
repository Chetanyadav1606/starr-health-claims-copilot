"""Check the evaluation contract on any running server, local or live.

  python scripts/contract_check.py https://your-host --files https://public-file-host/claims --claims CLM001,CLM008

  python scripts/contract_check.py https://your-host --held --claims CLM001,CLM008

--held sends file names instead of addresses: the server uses the files it already stores for that claim, so nothing has to be published.
--outside sends "network": false, a hospital outside Starr's network. For admissions in 2026 this must change nothing.
--files is a base URL under which <claim>/<file> can be downloaded by the server. Claims, policy numbers and expected
results come from the local dataset folder. Exits with 1 if anything differs from the contract; prints gold differences."""
import argparse, json, sys, time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
a = argparse.ArgumentParser(); a.add_argument("base"); a.add_argument("--files", default=""); a.add_argument("--held", action="store_true"); a.add_argument("--outside", action="store_true"); a.add_argument("--claims", default="CLM001"); a.add_argument("--timeout", type=int, default=240)
a = a.parse_args()
if bool(a.files) == a.held:
    sys.exit("Give either --files URL or --held")
index = {c["claim_id"]: c for c in json.loads((ROOT / "dataset/claims_index.json").read_text())}
gold = {g["claim_id"]: g for g in json.loads((ROOT / "dataset/gold_set_20.json").read_text())}
FIELDS = {"patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed"}
bad, started = 0, {}


def problem(msg):
    global bad
    bad += 1
    print("  CONTRACT", msg)


for cid in a.claims.split(","):
    c = index[cid]
    t = time.time()
    r = requests.post(a.base.rstrip("/") + "/api/eval/claims", timeout=30, json={"claim_id": cid, "policy_number": c["policy_number"], "network": not a.outside,
                      "files": [f if a.held else f"{a.files.rstrip('/')}/{cid}/{f}" for f in c["files"]]})
    print(cid, r.status_code, r.text[:120], f"accepted in {time.time() - t:.2f}s")
    if r.status_code != 200 or set(r.json()) != {"status_url"}:
        problem("POST response"); continue
    started[cid] = (requests.compat.urljoin(a.base, r.json()["status_url"]), t)
while started:
    for cid, (url, t) in list(started.items()):
        j = requests.get(url, timeout=30).json()
        if set(j) != {"status", "result"} or j["status"] not in ("queued", "processing", "ready", "failed") or (j["status"] != "ready") != (j["result"] is None):
            problem(f"{cid} status body {j}")
        if j["status"] in ("ready", "failed"):
            del started[cid]
            print(cid, j["status"], f"{time.time() - t:.1f}s", json.dumps(j["result"], ensure_ascii=True))
            r = j["result"]
            if not r:
                bad += 1; continue
            if set(r) != {"decision", "payable_amount", "fields", "fraud_flags", "claim_type"} or set(r["fields"]) != FIELDS or r["decision"] not in ("approve", "partial", "reject", "query") or r["claim_type"] not in ("inpatient", "daycare"):
                problem(f"{cid} result shape")
            if g := gold.get(cid):
                diff = [k for k in FIELDS if r["fields"][k] != g[k]] + [k for k in ("decision", "payable_amount") if r[k] != g[k]]
                print("  gold:", "all match" if not diff else f"differs on {diff}")
        elif time.time() - t > a.timeout:
            problem(f"{cid} timed out"); del started[cid]
    time.sleep(1)
sys.exit(1 if bad else 0)
