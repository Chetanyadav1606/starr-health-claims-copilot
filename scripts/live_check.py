"""Check a running server from outside: logins, stored claims, audit chain and the gold evaluation.
Usage: python scripts/live_check.py https://HOST [--save evals/REPORT-live.md]      Reads the supervisor account from .env."""
import sys
from pathlib import Path

import requests

ROOT, base = Path(__file__).resolve().parents[1], sys.argv[1].rstrip("/")
env = dict(ln.strip().split("=", 1) for ln in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if "=" in ln and not ln.startswith("#"))
user = next(u.split(":") for u in env["STARR_BOOTSTRAP_USERS"].strip("'\"").split(",") if u.endswith(":supervisor"))
s, bad = requests.Session(), 0


def check(name: str, ok: bool, detail=""):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", name, detail)


def get(path: str, **kw):
    return s.get(base + path, timeout=60, **kw)


for p in ("/api/claims", "/api/documents", "/api/documents/1/original", "/api/evaluation", "/api/audit", "/api/soap", "/api/fraud", "/api/claims/export.csv"):
    check(f"login needed: {p}", get(p).status_code == 401)
r = s.post(base + "/api/auth/login", json={"username": user[0], "password": user[1]}, timeout=60)
check("login, secure cookie", r.status_code == 200 and all(c.secure for c in s.cookies))
v = requests.Session()
d = v.get(base + "/api/auth/demo", timeout=60).json()
role = v.post(base + "/api/auth/login", json=d, timeout=60).json().get("role") if d.get("username") else "off"
if role != "off":  # the public demo login must be able to look and nothing else
    tries = [v.post(base + "/api/claims/CLM001/decision", json={"action": "query", "amount": 0, "reason": "must be refused"}, timeout=60), v.post(base + "/api/claims/bulk", json={"ids": [], "action": "reprocess"}, timeout=60),
             v.put(base + "/api/settings", json={}, timeout=60), v.get(base + "/api/claims/export.csv", timeout=60), v.get(base + "/api/documents/1/original", timeout=60)]
    check("demo login only looks", role == "viewer" and v.get(base + "/api/claims", timeout=60).ok and all(r.status_code == 403 for r in tries))
total, ready = get("/api/claims").json()["total"], get("/api/claims?status=ready").json()["total"]
check("60 processed claims", total >= 60 and ready >= 60, f"{ready} ready of {total}")
flags = {(c["claim_id"], c["flag"]) for c in get("/api/fraud").json()["items"]}
print("     fraud alerts:", sorted(flags))
v = get("/api/audit/verify").json()
check("audit chain intact", v["intact"], f"{v['checked']} events")
run = s.post(base + "/api/evaluation", json={"label": "Live server"}, timeout=60).json()["id"]
m = get(f"/api/evaluation/{run}").json()["metrics"]
check("gold: decisions, amounts, clauses", (m["decision_accuracy"], m["payable_mae"], m["clause_accuracy"]) == (1.0, 0.0, 1.0), f"field F1 {m['overall']['f1']}, clause reader {m.get('clause_reader')}")
print("     seconds per claim:", m["latency"])
if "--save" in sys.argv:
    Path(sys.argv[-1]).write_text(get(f"/api/evaluation/{run}?format=md").text, encoding="utf-8")
sys.exit(1 if bad else 0)
