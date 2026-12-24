"""Combine the parsed documents of one claim into claim-level fields.

Rules that matter for trust:
* every field keeps the document, page and box it was read from, plus the other readings of the same field;
* a name is replaced by the core-system spelling only if the difference is a pure OCR glyph confusion
  (Iyer / lyer); the raw reading is kept and the change is labelled "normalised";
* missing stays missing.
"""
from datetime import date
from decimal import Decimal

from .parse import BILL, ID, RX, SUMMARY, ParsedDoc, Value
from .text import confusable_key, name_matches

PRIORITY = {
    "patient_name": [SUMMARY, BILL, ID, "other", RX],
    "age": [SUMMARY, BILL], "gender": [SUMMARY, BILL], "patient_id": [SUMMARY, BILL],
    "hospital": [BILL, SUMMARY], "admission_date": [SUMMARY, BILL], "discharge_date": [SUMMARY, BILL],
    "diagnosis": [SUMMARY, BILL], "icd_code": [SUMMARY], "procedure": [SUMMARY], "day_care": [SUMMARY], "treating_doctor": [SUMMARY],
    "bill_no": [BILL], "bill_date": [BILL], "room": [BILL], "total_billed": [BILL],
    "policy_number": [BILL, ID], "dob": [ID], "sum_insured": [ID], "plan": [ID],
}
REQUIRED = ["patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed", "hospital"]
LOW_CONFIDENCE = 0.80


def _digits(v: Value | None) -> str:
    return "".join(ch for ch in str(v.value).replace("O", "0") if ch.isdigit()) if v else ""


def same_page(a: ParsedDoc, b: ParsedDoc) -> bool:
    """Is b another scan of a? Compared on content, because OCR may read one character of a number differently.
    Missing this would count a bill twice, so either the number or the full list of charges is enough."""
    if a.doc_type != b.doc_type or a.subtype != b.subtype:
        return False
    fa, fb = a.fields, b.fields
    if a.doc_type == BILL:
        amounts = lambda d: sorted(i["amount"] for i in d.line_items)  # noqa: E731
        na, nb = _digits(fa.get("bill_no")), _digits(fb.get("bill_no"))
        return bool(na and na == nb) or (len(a.line_items) >= 3 and amounts(a) == amounts(b))
    keys = {SUMMARY: ("patient_id", "admission_date", "discharge_date", "diagnosis"), ID: ("policy_number", "dob", "patient_name"),
            RX: ("patient_name", "rx_date"), "other": ("patient_name", "collected")}.get(a.doc_type, ())
    shared = [k for k in keys if k in fa and k in fb]
    same = sum(_same(k, fa[k].value, fb[k].value) for k in shared)
    if a.doc_type == RX and [confusable_key(str(m.value)) for m in a.medicines] != [confusable_key(str(m.value)) for m in b.medicines]:
        return False
    return len(shared) >= 2 and same >= max(2, len(shared) - 1)


def merge(docs: list[tuple[int, str, ParsedDoc]], member: dict | None = None) -> dict:
    """docs: (document id, filename, parsed). A file holding several documents appears once per document.
    Returns the claim's extraction record."""
    duplicates, unique, altered = {}, [], []
    for did, fname, d in docs:
        twin = next((u for u in unique if same_page(u[2], d)), None)
        if not twin:
            unique.append((did, fname, d))
            continue
        duplicates[did] = twin[0]
        if d.doc_type == BILL and sorted(i["amount"] for i in d.line_items) != sorted(i["amount"] for i in twin[2].line_items):
            altered.append(f"{twin[1]} and {fname} carry the same bill number but different charges; only {twin[1]} was counted.")

    kept = {did for did, _, _ in unique}
    duplicates = {did: first for did, first in duplicates.items() if did not in kept}  # a file is a repeat only if all of it is

    readings: dict[str, list[dict]] = {}
    for did, fname, d in unique:
        for key, v in d.fields.items():
            readings.setdefault(key, []).append({**v.to_dict(), "document_id": did, "document": fname, "doc_type": d.doc_type})

    fields = {}
    for key, order in PRIORITY.items():
        cands = [r for t in order for r in readings.get(key, []) if r["doc_type"] == t]
        if not cands:
            continue
        # the reading most documents agree on wins, document priority breaks ties; disagreement is always recorded
        best = max(cands, key=lambda r: (sum(_same(key, r["value"], o["value"]) for o in cands), -cands.index(r)))
        cands = [r for r in cands if r is not best]
        best = dict(best)
        agree = [r for r in cands if _same(key, r["value"], best["value"])]
        differ = [r for r in cands if not _same(key, r["value"], best["value"]) and r["doc_type"] != RX]
        best["origin"] = "extracted"
        best["corroborated_by"] = len(agree)
        best["conflicts"] = [{k: r[k] for k in ("value", "document", "document_id", "page", "doc_type")} for r in differ]
        best["status"] = "conflict" if differ else "verified" if agree else "low_confidence" if best["confidence"] < LOW_CONFIDENCE else "single_source"
        fields[key] = best

    if member and "patient_name" in fields:
        n = fields["patient_name"]
        ref = member["member_name"]
        if n["value"] != ref and name_matches(n["value"], ref):
            n["value"], n["normalised"] = ref, "OCR glyph confusion corrected against the core member record"

    bills = [(did, fname, d) for did, fname, d in unique if d.doc_type == BILL]
    items, unparsed = [], []
    for did, fname, d in bills:
        for it in d.line_items:
            items.append({**it, "amount": float(it["amount"]), "document_id": did, "document": fname})
        unparsed += [{**u, "document_id": did, "document": fname} for u in d.unparsed_rows]
    item_total = sum((Decimal(str(i["amount"])) for i in items), Decimal(0))
    stated = [r["value"] for r in readings.get("total_billed", []) if r["doc_type"] == BILL]
    stated_total = float(sum(Decimal(str(s)) for s in stated)) if stated else None
    if "total_billed" in fields:
        tb = fields["total_billed"]
        tb["stated_total"], tb["line_item_total"] = stated_total, float(item_total)
        if items and abs(Decimal(str(stated_total)) - item_total) > 1:
            tb["value"], tb["status"] = float(item_total), "conflict"
            tb["normalised"] = f"Printed total {stated_total:,.2f} disagrees with the itemised charges; the itemised sum is reported"
        elif len(bills) > 1:
            tb["value"] = stated_total
    elif items:
        i0 = items[0]
        fields["total_billed"] = {"value": float(item_total), "raw": "", "confidence": min(i["confidence"] for i in items), "page": i0["page"],
                                  "box": i0["box"], "document_id": i0["document_id"], "document": i0["document"], "doc_type": BILL,
                                  "origin": "deterministic", "status": "low_confidence", "conflicts": [], "corroborated_by": 0,
                                  "normalised": "No printed total was readable; sum of line items",
                                  "stated_total": None, "line_item_total": float(item_total)}

    return {
        "fields": fields, "readings": readings, "line_items": items, "unparsed_rows": unparsed,
        "missing": [k for k in REQUIRED if k not in fields],
        "duplicate_documents": {str(k): v for k, v in duplicates.items()},
        "missing_documents": [t for t in (BILL, SUMMARY, ID, RX) if not any(d.doc_type == t for _, _, d in unique)],
        "medicines": [{**m.to_dict(), "document_id": did, "document": fname} for did, fname, d in unique for m in d.medicines],
        "bill_count": len(bills), "altered_copies": altered,
    }


def _same(key, a, b) -> bool:
    if key in ("patient_name", "hospital", "diagnosis"):
        return confusable_key(str(a)) == confusable_key(str(b))
    if key == "policy_number":
        return str(a).replace("O", "0") == str(b).replace("O", "0")
    return a == b


def as_date(f: dict | None) -> date | None:
    return date.fromisoformat(f["value"]) if f else None
