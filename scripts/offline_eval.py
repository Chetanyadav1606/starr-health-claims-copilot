"""Run merge + fraud + adjudication over cached OCR and compare with the gold set. No server, DB or network.
Usage: python scripts/offline_eval.py [--all] [--bundle]
--bundle treats all pages of a claim as one scanned file, to test page classification (needs data/ocr_cache and data/policy_cache.json)"""
import json, sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
from app.services.extraction.ocr import PageOCR
from app.services.extraction.parse import parse_file
from app.services.extraction.merge import merge
from app.services.fraud.checks import run_checks, blocking, bill_fingerprint
from app.services.adjudication.build import adjudicate_claim

index = json.loads((ROOT / "dataset/claims_index.json").read_text())
gold = {g["claim_id"]: g for g in json.loads((ROOT / "dataset/gold_set_20.json").read_text())}
pol = json.loads((ROOT / "data/policy_cache.json").read_text())
cache = defaultdict(dict)
for f in (ROOT / "data/ocr_cache").glob("*.json"):
    c, n = f.stem.split("__"); cache[c][n] = [PageOCR.from_dict(x) for x in json.loads(f.read_text())]
earlier, ok, n = [], 0, 0
for c in index:
    cid = c["claim_id"]
    if len(cache[cid]) < len(c["files"]): continue
    m = pol[c["policy_number"]]
    if "--bundle" in sys.argv:
        pages = [p for f in c["files"] for p in cache[cid][f]]
        for no, p in enumerate(pages, 1): p.page = no
        cache[cid] = {"bundle": pages}; c["files"] = ["bundle"]
    x = merge([(i, f, d) for i, f in enumerate(c["files"]) for d in parse_file(cache[cid][f])], m)
    flags = run_checks(x, m, earlier); earlier.append((cid, bill_fingerprint(x)))
    r = adjudicate_claim(x, m, blocking(flags))
    f = {k: x["fields"].get(k, {}).get("value") for k in ("patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed")}
    s = r["summary"]; g = gold.get(cid); bad = []
    if g:
        n += 1
        for k in f:
            if f[k] != g[k]: bad.append(f"{k}: {f[k]} != {g[k]}")
        if r["decision"] != g["decision"]: bad.append(f"decision {r['decision']} != {g['decision']}")
        if r["payable_amount"] != g["payable_amount"]: bad.append(f"payable {r['payable_amount']} != {g['payable_amount']}")
        if r["clauses"] != sorted(set(g["policy_clauses"])): bad.append(f"clauses {r['clauses']} != {g['policy_clauses']}")
        ok += not bad
    np_pct = round(float(s["non_payable"] / s["line_item_total"] * 100), 1) if s["line_item_total"] else None
    if bad or "--all" in sys.argv:
        print(cid, m["plan"], "GOLD" if g else "", f["patient_name"], f["admission_date"], f["discharge_date"], f["diagnosis"], f["total_billed"],
              "|", r["decision"], r["payable_amount"], r["clauses"], f"np={np_pct}%", [(q["flag"], q["category"][:9], q["explanation"]) for q in flags],
              "MISSING" + str(x["missing"]) if x["missing"] else "", "REVIEW" + str(r["review"]) if r["review"] else "", "DUPDOC" if x["duplicate_documents"] else "",
              "NODOC" + str(x["missing_documents"]) if x["missing_documents"] else "", "  <<<" + "; ".join(bad) if bad else "")
print(f"gold claims exact on all fields, decision, amount, clauses: {ok}/{n}")
