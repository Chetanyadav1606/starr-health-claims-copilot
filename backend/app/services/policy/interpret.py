"""Policy interpretations for a claim: which clause applies, its exact wording, what it means here."""
from ..adjudication.engine import inr
from .. import llm
from .catalog import get_catalog


def interpretations(x: dict, adj: dict, member: dict) -> list[dict]:
    plan = get_catalog()[member["plan"]]
    s, room, f = adj["summary"], adj["room"], x["fields"]
    conf = lambda *keys: round(min([f[k]["confidence"] for k in keys if k in f] or [0]), 2)  # noqa: E731
    out = []

    def add(clause, applies, text, confidence, review=False, source="rules engine"):
        out.append({**plan.cite(clause), "applies": applies, "interpretation": text, "confidence": confidence,
                    "needs_review": review, "source": source})

    waiting = next((st for st in adj["steps"] if st["code"] == "not_payable"), None)
    for c, label in (("3.1", "30-day initial waiting period"), ("3.2", "24-month specific waiting period")):
        hit = bool(waiting and waiting["clause"] == c)
        note = next((r for r in adj["review"] if c in r), None)
        add(c, hit, f"{waiting['title']}: {waiting['calculation']}. Nothing is payable." if hit else note or
            f"The {label} does not block this claim (policy started {member['first_policy_start_date']}, "
            f"admission {f['admission_date']['value'] if 'admission_date' in f else 'unknown'}, diagnosis {f['diagnosis']['value'] if 'diagnosis' in f else 'unknown'}).",
            conf("admission_date", "diagnosis"), bool(note))
    if room["rate"]:
        add("4.1", room["over_limit"], f"Room charged at {inr(room['rate'])}/day against a limit of {room['limit_text']}. "
            + (f"Rent above the limit is not paid: {inr(s['room_rent_deduction'])} deducted." if room["over_limit"] else "Within the limit."), conf("room"))
        if room["over_limit"]:
            add("4.2", True, f"Nursing, doctor visits, surgeon, anaesthetist and OT charges are paid at {float(room['ratio']) * 100:.2f}%: "
                f"{inr(s['proportionate_deduction'])} deducted. Pharmacy, implants, consumables and diagnostics are not reduced.", conf("room"))
    if adj["claim_type"] == "cataract":
        add("4.3", bool(s["sub_limit_deduction"]), f"Cataract surgery is capped at {inr(plan.cataract_limit)} per eye after other deductions; "
            f"{inr(s['sub_limit_deduction'])} is above the cap.", conf("diagnosis"))
    named = [ln["name"] for ln in adj["lines"] if ln["rule"] == "non_payable_item"]
    if named:
        add("5.1", True, f"{', '.join(named)}: listed as not payable, {inr(s['non_payable'])} deducted.",
            round(min(i["match"] for i in x["line_items"] if i["category"] == "non_payable"), 2))
    for ln in adj["lines"]:
        if ln["rule"] == "unrecognised_item":
            hint = llm.interpret_item(ln["name"], plan.clauses["5.1"].text)
            txt = f"“{ln['name']}” ({inr(ln['original'])}) is not named anywhere in the policy. No deduction was made."
            if hint:
                txt += (f" Model suggestion: could be read as “{hint['matched_term']}”." if hint["suggests_non_payable"]
                        else " Model suggestion: does not match the non-payable list.") + f" {hint['why']}"
            add("5.1", False, txt, 0.4, True, "language model suggestion" if hint else "rules engine")
    add("6.1", bool(s["copay_percent"]), next((f"{st['title']}: {st['calculation']}." for st in adj["steps"] if st["code"] == "copay"),
        f"No co-payment is due (age at admission {adj['age_at_admission']})."), 1.0)
    if adj.get("investigation_clause"):
        add("7.4", True, "The documents contain an inconsistency, so the claim goes to an officer. The payable amount shown is what the rules give if the documents are accepted.", 1.0, True)
    return out
