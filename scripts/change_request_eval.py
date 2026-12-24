"""Before and after change request M7, on made-up claims with amounts worked out by hand, and on the gold set.
Usage: python scripts/change_request_eval.py [--save]      Writes evals/CHANGE_REQUEST.md with --save.

Each case in evals/change_request_cases.json is drawn as a bill and a discharge summary, read by the real OCR and
parser, checked for fraud and calculated twice: with the rules of version 1.1 for every date ("before") and with the
rule set for the admission date ("after"). No server, database or network is used."""
import json, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.adjudication.build import adjudicate_claim  # noqa: E402
from app.services.adjudication.engine import age_on, load_rules  # noqa: E402
from app.services.extraction.merge import merge  # noqa: E402
from app.services.extraction.ocr import PageOCR, ocr_file  # noqa: E402
from app.services.extraction.parse import parse_file  # noqa: E402
from app.services.fraud.checks import blocking, run_checks  # noqa: E402
from sample_docs import sheet  # noqa: E402

OLD = load_rules()[0]
kind = lambda r: "daycare" if r["claim_type"] == "daycare" else "inpatient"  # noqa: E731


def read(c: dict, i: int, folder: Path) -> tuple[dict, dict]:
    name, hosp = f"Sample Person {'ABCDEFGHJ'[i]}", "Example Demo Hospital"
    age = age_on(date.fromisoformat(c["born"]), date.fromisoformat(c["admitted"]))
    stay = [("Admitted:", c["admitted"]), ("Discharged:", c["discharged"])]
    bill = sheet(hosp, "FINAL BILL / INVOICE", [("GSTIN", "27AAAAA0000A1Z5"), ("Bill No:", f"DEMO/2027/{2000 + i}"), ("Bill Date:", c["discharged"]), ("Patient:", name), ("Age / Sex:", f"{age} / F"), *stay, ("Room:", c["room"])],
                 c["items"], sum(v for _, v in c["items"]))
    summ = sheet(hosp, "DISCHARGE SUMMARY", [("Name:", name), ("Age:", f"{age} years"), ("Sex:", "F"), ("IP No:", f"IP{880100 + i}"), ("Date of admission:", c["admitted"]), ("Date of discharge:", c["discharged"]),
                 ("Diagnosis:", c["diagnosis"]), ("Procedure:", c["procedure"]), ("Treating doctor:", "Dr. Example"), *([("Type of admission:", c["summary_says"])] if "summary_says" in c else []), ("Course in hospital:", "Recovered well.")])
    parsed = []
    for n, (fn, data) in enumerate((("bill.jpg", bill), ("discharge_summary.jpg", summ))):
        f = folder / f"{c['id']}-{fn}"
        f.write_bytes(data)
        parsed += [(n, fn, d) for d in parse_file(ocr_file(f))]
    member = {"member_name": name, "plan": c["plan"], "age": age, "date_of_birth": c["born"], "sum_insured": 500000, "first_policy_start_date": c.get("start", "2021-05-01")}
    return merge(parsed, member), member


def score(rows: list[dict], side: str) -> list[str]:
    n = len(rows)
    return [f"{sum(r[side]['decision'] == r['case']['decision'] for r in rows)}/{n}", f"{sum(r[side]['payable_amount'] == r['case']['payable'] for r in rows)}/{n}",
            f"₹{sum(abs(r[side]['payable_amount'] - r['case']['payable']) for r in rows) / n:,.0f}", f"{sum(kind(r[side]) == r['case']['claim_type'] for r in rows)}/{n}"]


def gold_cases() -> list[dict]:
    """The 20 gold claims from the saved OCR, if the dataset is on this computer."""
    files = [ROOT / p for p in ("dataset/gold_set_20.json", "dataset/claims_index.json", "data/policy_cache.json")]
    if not all(f.exists() for f in files):
        return []
    gold, index, members = (json.loads(f.read_text(encoding="utf-8")) for f in files)
    index, out = {c["claim_id"]: c for c in index}, []
    for g in gold:
        c = index[g["claim_id"]]
        pages = lambda f: [PageOCR.from_dict(p) for p in json.loads((ROOT / f"data/ocr_cache/{c['claim_id']}__{f}.json").read_text())]  # noqa: E731, B023
        m = members[c["policy_number"]]
        x = merge([(i, f, d) for i, f in enumerate(c["files"]) for d in parse_file(pages(f))], m)
        flags = blocking(run_checks(x, m, []))
        out.append({"case": {"id": g["claim_id"], "decision": g["decision"], "payable": g["payable_amount"], "claim_type": "inpatient"},
                    "before": adjudicate_claim(x, m, flags, rules=OLD), "after": adjudicate_claim(x, m, flags, network=False)})  # even "outside the network" must not matter in 2026
    return out


rows = []
with tempfile.TemporaryDirectory() as t:
    for i, c in enumerate(json.loads((ROOT / "evals/change_request_cases.json").read_text(encoding="utf-8"))):
        x, m = read(c, i, Path(t))
        flags = blocking(run_checks(x, m, []))
        rows.append({"case": c, "before": adjudicate_claim(x, m, flags, rules=OLD), "after": adjudicate_claim(x, m, flags, network=c["network"])})
gold = gold_cases()
out = ["# Change request M7: before and after", "", "Written by `python scripts/change_request_eval.py --save`. The expected amounts were worked out by hand from the change request and the policy wording.", "",
       "| Set | Rules | Decisions | Payable exact | Mean error | Claim type |", "|---|---|---|---|---|---|"]
for name, rs in (("9 new claims", rows), ("20 gold claims, all admitted in 2026", gold)):
    if rs:
        out += [f"| {name} | {label} | " + " | ".join(score(rs, side)) + " |" for label, side in (("Before (version 1.1)", "before"), ("After (version 1.2)", "after"))]
yes = lambda b: "yes" if b else "no"  # noqa: E731
out += ["", "## The new claims", "", "| Case | Covers | What | In network | Expected | Before | After | Working |", "|---|---|---|---|---|---|---|---|"]
for r in rows:
    c, b, a = r["case"], r["before"], r["after"]
    out.append(f"| {c['id']} | {c['covers']} | {c['what']}. {c['plan'].capitalize()}, admitted {c['admitted']} | {yes(c['network'])} | {c['decision']} ₹{c['payable']:,} | {b['decision']} ₹{int(b['payable_amount']):,} | {a['decision']} ₹{int(a['payable_amount']):,}, {kind(a)} | {c['working']} |")
out += ["", "People, hospitals and bills are invented. The pictures are cleaner than real scans, so these cases test the rules and the reading of new words, not difficult photos. Version 1.1 had no claim type, so it is scored as if it had always answered inpatient.", ""]
text = "\n".join(out)
print(text)
if "--save" in sys.argv:
    # shown in the Evaluation centre
    side = lambda r: {"decision": r["decision"], "payable": int(r["payable_amount"]), "claim_type": kind(r)}  # noqa: E731
    summary = [{"set": n, "before": score(rs, "before"), "after": score(rs, "after")} for n, rs in (("9 new claims", rows), ("20 gold claims", gold)) if rs]
    cases = [{k: r["case"][k] for k in ("id", "covers", "what", "plan", "network", "admitted", "decision", "payable", "claim_type", "working")} | {"before": side(r["before"]), "after": side(r["after"])} for r in rows]
    (ROOT / "backend/app/services/adjudication/change_request_eval.json").write_text(json.dumps({"summary": summary, "cases": cases}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (ROOT / "evals/CHANGE_REQUEST.md").write_text(text, encoding="utf-8", newline="\n")
ok = all(r["after"]["payable_amount"] == r["case"]["payable"] and r["after"]["decision"] == r["case"]["decision"] and kind(r["after"]) == r["case"]["claim_type"] for r in rows + gold)
sys.exit(0 if ok else 1)
