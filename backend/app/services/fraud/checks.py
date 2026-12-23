"""The four mandatory fraud checks. A flag routes a claim to an officer; it never rejects one.

Categories: confirmed_inconsistency (two readable facts contradict each other), suspicious_indicator
(pattern worth investigating), unverified_anomaly (could be an OCR misread, so it needs eyes first).
Only the first two are blocking; the third is shown but does not, by itself, turn a claim into a query.
"""
import re
from datetime import date, timedelta
from decimal import Decimal

from ..adjudication.engine import age_on, inr
from ..extraction.text import confusable_key, similarity, squash

DUPLICATE, DATES, TOTAL, IDENTITY = "duplicate_bill", "impossible_dates", "total_mismatch", "name_age_mismatch"
DOC_NAMES = {"bill": "bill", "discharge_summary": "discharge summary", "id": "member ID card", "prescription": "prescription", "other": "report"}


def _ev(r: dict, label: str) -> dict:
    return {"label": label, "value": r["value"], "raw": r.get("raw"), "document_id": r["document_id"],
            "document": r["document"], "page": r["page"], "box": r["box"], "confidence": r["confidence"]}


def _flag(flag, severity, category, explanation, evidence, related=()):
    return {"flag": flag, "severity": severity, "category": category, "explanation": explanation,
            "evidence": evidence, "related_claims": list(related)}


def check_dates(x: dict) -> list[dict]:
    out, by_doc = [], {}
    for key in ("admission_date", "discharge_date"):
        for r in x["readings"].get(key, []):
            by_doc.setdefault((r["document_id"], r["doc_type"]), {})[key] = r
    bad = [d for d in by_doc.values() if len(d) == 2 and d["discharge_date"]["value"] < d["admission_date"]["value"]]
    if bad:
        a, d = bad[0]["admission_date"], bad[0]["discharge_date"]
        note = ""
        room = x["fields"].get("room")
        if room and room["value"].get("days"):
            implied = date.fromisoformat(a["value"]) + timedelta(days=room["value"]["days"])
            note = f" The bill charges {room['value']['days']} room day(s), which would imply discharge on {implied}."
        ev = [_ev(v, f"{DOC_NAMES[v['doc_type']]}: {k.replace('_', ' ')}") for b in bad for k, v in b.items()]
        out.append(_flag(DATES, "high", "confirmed_inconsistency",
                         f"Discharge {d['value']} is before admission {a['value']} on {len(bad)} document(s).{note}", ev))
        return out
    for key in ("admission_date", "discharge_date"):
        rs = x["readings"].get(key, [])
        if len({r["value"] for r in rs}) > 1:
            out.append(_flag(DATES, "high", "confirmed_inconsistency",
                             f"The documents give different {key.replace('_', ' ')}s: " + ", ".join(f"{r['value']} ({DOC_NAMES[r['doc_type']]})" for r in rs),
                             [_ev(r, f"{DOC_NAMES[r['doc_type']]}: {key.replace('_', ' ')}") for r in rs]))
    return out[:1]


def check_total(x: dict) -> list[dict]:
    t = x["fields"].get("total_billed")
    if not t or not x["line_items"] or t.get("stated_total") is None:
        return []
    stated, items = Decimal(str(t["stated_total"])), Decimal(str(t["line_item_total"]))
    if abs(stated - items) <= 1:
        return []
    weak = bool(x["unparsed_rows"]) or min(i["confidence"] for i in x["line_items"]) < 0.80 or t["confidence"] < 0.80
    return [_flag(TOTAL, "medium" if weak else "high", "unverified_anomaly" if weak else "confirmed_inconsistency",
                  f"The printed total is {inr(stated)} but the line items add up to {inr(items)} (difference {inr(stated - items)})."
                  + (" Some rows were hard to read, so check the bill image first." if weak else ""),
                  [{**_ev({**t, "value": float(stated)}, "Printed total")},
                   *[_ev({**i, "value": i["amount"], "raw": i["raw"]}, i["name"]) for i in x["line_items"]]])]


def check_identity(x: dict, member: dict | None) -> list[dict]:
    problems, ev, weak = [], [], True
    names = x["readings"].get("patient_name", [])
    ref = member["member_name"] if member else (x["fields"].get("patient_name") or {}).get("value")
    for r in names:
        if not ref or confusable_key(r["value"]) == confusable_key(ref):
            continue
        sim = similarity(r["value"], ref)
        handwritten = r["doc_type"] == "prescription"
        if sim >= (0.80 if handwritten else 0.90):
            continue  # a stray OCR character, not a different person
        problems.append(f"{DOC_NAMES[r['doc_type']]} names “{r['value']}”, the policy is held by “{ref}”")
        ev.append(_ev(r, f"{DOC_NAMES[r['doc_type']]}: patient name"))
        weak = weak and (handwritten or r["confidence"] < 0.80)
    admission = x["fields"].get("admission_date")
    if member and member.get("date_of_birth"):
        on = date.fromisoformat(admission["value"]) if admission else date.today()
        expected = age_on(date.fromisoformat(member["date_of_birth"]), on)
        for r in x["readings"].get("age", []):
            if abs(r["value"] - expected) > 1 and abs(r["value"] - member["age"]) > 1:
                problems.append(f"{DOC_NAMES[r['doc_type']]} says age {r['value']}, date of birth {member['date_of_birth']} gives {expected}")
                ev.append(_ev(r, f"{DOC_NAMES[r['doc_type']]}: age"))
                weak = weak and r["confidence"] < 0.80
        for r in x["readings"].get("dob", []):
            if r["value"] != member["date_of_birth"]:
                problems.append(f"member ID card shows date of birth {r['value']}, the core system has {member['date_of_birth']}")
                ev.append(_ev(r, "member ID card: date of birth"))
                weak = weak and r["confidence"] < 0.80
    if not problems:
        return []
    return [_flag(IDENTITY, "medium" if weak else "high", "unverified_anomaly" if weak else "confirmed_inconsistency",
                  "Patient identity does not match: " + "; ".join(problems) + ".", ev)]


def bill_fingerprint(x: dict) -> dict:
    """What makes a bill recognisable in another claim, robust to OCR noise."""
    f = x["fields"]
    get = lambda k: f[k]["value"] if k in f else None  # noqa: E731
    return {
        "bill_no": re.sub(r"[^A-Z0-9]", "", (get("bill_no") or "").upper()).replace("O", "0"),
        "hospital": squash(get("hospital") or ""), "admission": get("admission_date"), "discharge": get("discharge_date"),
        "patient": confusable_key(get("patient_name") or ""),
        "items": sorted((i["category"], i["amount"]) for i in x["line_items"]),
        "total": (f.get("total_billed") or {}).get("line_item_total"),
    }


def check_duplicates(x: dict, earlier: list[tuple[str, dict]]) -> list[dict]:
    """earlier: (claim id, fingerprint) of claims received before this one."""
    me, out = bill_fingerprint(x), []
    for cid, fp in earlier:
        why = []
        if me["bill_no"] and me["bill_no"] == fp["bill_no"]:
            why.append(f"same bill number {x['fields']['bill_no']['value']}")
        same_items = len(me["items"]) >= 3 and [list(i) for i in me["items"]] == [list(i) for i in fp["items"]]
        if same_items and me["hospital"] == fp["hospital"]:
            why.append(f"identical line items totalling {inr(me['total'])} at the same hospital")
        if not why:
            continue
        strong = len(why) == 2
        ev = [_ev(x["fields"][k], n) for k, n in (("bill_no", "Bill number"), ("hospital", "Hospital"), ("total_billed", "Total billed")) if k in x["fields"]]
        out.append(_flag(DUPLICATE, "high" if strong else "medium", "confirmed_inconsistency" if strong else "suspicious_indicator",
                         f"This bill was already submitted under {cid}: " + " and ".join(why) + ".", ev, [cid]))
    if len(out) > 1:
        out[0]["related_claims"] = sorted({c for o in out for c in o["related_claims"]})
        out[0]["explanation"] = f"This bill appears in {len(out)} earlier claims: {', '.join(out[0]['related_claims'])}."
    return out[:1]


def run_checks(x: dict, member: dict | None, earlier: list[tuple[str, dict]]) -> list[dict]:
    return check_duplicates(x, earlier) + check_dates(x) + check_total(x) + check_identity(x, member)


def blocking(flags: list[dict]) -> list[str]:
    return sorted({f["flag"] for f in flags if f["category"] != "unverified_anomaly"})
