"""Policy interpretations for a claim: which clause applies, its exact wording, what it means here."""
from ..adjudication.engine import inr
from .catalog import get_catalog


def interpretations(x: dict, adj: dict, member: dict) -> list[dict]:
    plan = get_catalog()[member["plan"]]
    s, room, f = adj["summary"], adj["room"], x["fields"]
    conf = lambda *keys: round(min([f[k]["confidence"] for k in keys if k in f] or [0]), 2)  # noqa: E731
    out, ai = [], adj.get("ai_review") or {}
    readings = {r["clause"]: r for r in ai.get("readings", []) if "answer" in r}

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
    excluded = bool(waiting and waiting["clause"] == "5.2")
    if excluded or "5.2" in readings:
        add("5.2", excluded, f"{waiting['title']}: {waiting['calculation']}. Nothing is payable." if excluded else
            "The diagnosis and procedure do not match an exclusion.", conf("diagnosis"), excluded)
    if adj["claim_type"] == "daycare":
        add("1.1", True, "Day-care claim: the 24-hour stay is not required, and the room rent limit (4.1) and proportionate deduction (4.2) are not used. "
            "Non-payable items, waiting periods, the cataract sub-limit and co-payment still apply. Rule in force for admissions from 1 January 2027.", conf("admission_date", "discharge_date"))
    elif room["rate"]:
        add("4.1", room["over_limit"], f"Room charged at {inr(room['rate'])}/day against a limit of {room['limit_text']}. "
            + (f"Rent above the limit is not paid: {inr(s['room_rent_deduction'])} deducted." if room["over_limit"] else "Within the limit."), conf("room"))
        if room["over_limit"]:
            add("4.2", True, f"Nursing, doctor visits, surgeon, anaesthetist and OT charges are paid at {float(room['ratio']) * 100:.2f}%: "
                f"{inr(s['proportionate_deduction'])} deducted. Pharmacy, implants, consumables and diagnostics are not reduced.", conf("room"))
    if adj.get("treatment", adj["claim_type"]) == "cataract":
        add("4.3", bool(s["sub_limit_deduction"]), f"Cataract surgery is capped at {inr(plan.cataract_limit)} per eye after other deductions; "
            f"{inr(s['sub_limit_deduction'])} is above the cap.", conf("diagnosis"))
    named = [ln["name"] for ln in adj["lines"] if ln["rule"] == "non_payable_item"]
    if named:
        add("5.1", True, f"{', '.join(named)}: listed as not payable, {inr(s['non_payable'])} deducted.",
            round(min(i["match"] for i in x["line_items"] if i["category"] == "non_payable"), 2))
    for ln in adj["lines"]:
        if ln["rule"] == "unrecognised_item":
            hint = ai.get("items", {}).get(ln["name"])
            txt = f"“{ln['name']}” ({inr(ln['original'])}) is not named anywhere in the policy. No deduction was made."
            if hint:
                txt += (f" Model suggestion: could be read as “{hint['matched_term']}”." if hint["suggests_non_payable"]
                        else " Model suggestion: does not match the non-payable list.") + f" {hint['why']}"
            add("5.1", False, txt, 0.4, True, "language model suggestion" if hint else "rules engine")
    parts = [p["clause"] for p in s.get("copay_parts", [])] if "copay_parts" in s else ["6.1"] * bool(s["copay_percent"])
    worked = next((f"{st['title']}: {st['calculation']}." for st in adj["steps"] if st["code"] == "copay"), None)
    add("6.1", "6.1" in parts, worked if worked and "6.1" in parts else f"No co-payment is due under this clause (age at admission {adj['age_at_admission']}).", 1.0)
    net = adj.get("network", {"used": False})
    if net["used"]:
        inside = net["in_network"]
        add("1.2", inside is False, "It is not known whether this hospital is in the network, so the 15% co-payment is not included yet." if inside is None
            else "The hospital is in the network. No extra co-payment." if inside
            else f"{worked or 'Nothing is payable, so no co-payment is taken.'} Client rule for admissions from 1 January 2027: 15% more for a hospital outside the network, at most 30% in total.", 1.0, inside is None)
    if adj.get("investigation_clause"):
        add("7.4", True, "The documents contain an inconsistency, so the claim goes to an officer. The payable amount shown is what the rules give if the documents are accepted.", 1.0, True)
    for i in out:
        r = readings.get(i["clause"])
        if r and r["status"] == "read" and i["clause"] in ("3.1", "3.2", "5.2"):
            i["model"] = {"name": ai["model"], "question": r["question"], "answer": r["answer"], "quote": r["quote"], "why": r["why"], "agrees": r["agrees"]}
            i["needs_review"] = i["needs_review"] or r["agrees"] is False
    return out
