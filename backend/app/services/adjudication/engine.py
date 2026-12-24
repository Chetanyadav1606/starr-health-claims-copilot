"""Deterministic adjudication. Pure function: same inputs -> same rupees. No I/O, no model calls.

Order of operations, taken from the wording:
  1. waiting periods (3.1, 3.2) and exclusions (5.2)     -> nothing payable
  2. non-payable items (5.1)                             -> removed line by line
  3. room rent limit (4.1)                               -> capped per day
  4. proportionate deduction (4.2)                       -> only the five heads the clause names
  5. cataract sub-limit (4.3)    "after other deductions"
  6. sum insured (1.3)           "maximum amount payable in a policy year"
  7. co-payment (6.1)            "after all other deductions and sub-limits"
Admissions from 1 Jan 2027 (change request M7): day-care claims skip steps 3 and 4, and step 7 adds 15% for a
hospital outside the network, up to 30% in total.
Every line is rounded to the rupee (half up) before summing; this reproduces the gold set exactly.

rules.json holds one rule set per effective date. The admission date picks the set, never today's date, so a
claim gives the same amount whenever it is processed.
"""
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

from ..extraction.text import squash
from ..policy.catalog import PlanRules

PROPORTIONATE = {"nursing", "doctor_visit", "surgeon", "anaesthetist", "ot"}
UNREDUCED = {"pharmacy", "implants", "consumables", "diagnostics"}
HUNDRED = Decimal(100)


@dataclass
class Member:
    plan: str
    name: str
    date_of_birth: date | None
    age: int | None
    sum_insured: Decimal
    first_policy_start: date


@dataclass
class ClaimInput:
    diagnosis: str | None
    procedure: str | None
    admission: date | None
    discharge: date | None
    room_type: str                      # normal | icu
    room_rate: Decimal | None
    room_days: int | None
    total_billed: Decimal | None        # as printed on the bill
    items: list[dict] = field(default_factory=list)   # {name, category, amount}
    fraud_flags: list[str] = field(default_factory=list)
    says_daycare: bool = False          # the discharge summary says "day care"
    network: bool | None = None         # is the hospital in Starr's network; None = not known


@lru_cache
def load_rules() -> list[dict]:
    """All rule sets, oldest first. In the file, a set lists only what differs from the one before it."""
    out: list[dict] = []
    for v in json.loads((Path(__file__).parent / "rules.json").read_text(encoding="utf-8"))["versions"]:
        out.append({**(out[-1] if out else {}), **v})
    return out


def rules_for(admission: date | None) -> dict:
    """The rule set in force on the admission date. Without a date the first set is used, and the claim is a query anyway."""
    on = admission.isoformat() if admission else ""
    return [r for r in load_rules() if (r["effective_from"] or "") <= on][-1]


def rupee(x: Decimal) -> Decimal:
    return x.quantize(Decimal(1), ROUND_HALF_UP)


def inr(x) -> str:
    """Indian digit grouping: 1234567 -> ₹12,34,567"""
    n = int(rupee(Decimal(x)))
    s, sign = str(abs(n)), "-" if n < 0 else ""
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while head:
            parts.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(parts) + "," + tail
    return f"{sign}₹{s}"


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    last = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, last))


def detect_treatment(c: ClaimInput, rules: dict) -> dict:
    diag, proc = squash(c.diagnosis or ""), squash(c.procedure or "")
    cats = {i["category"] for i in c.items}
    for t in rules["treatments"]:
        if t.get("default") or any(squash(k) in diag for k in t.get("diagnosis_any", []) if diag) or \
           any(squash(k) in proc for k in t.get("procedure_any", []) if proc) or \
           cats & set(t.get("line_items_any", [])):
            return t
    raise ValueError("rules.json has no default treatment")


def is_daycare(c: ClaimInput, rules: dict) -> bool:
    return bool(rules["daycare"]) and (c.says_daycare or bool(c.admission and c.admission == c.discharge))


EXCLUDED = ("cosmetic", "selfinflicted", "suicid")  # words that point to clause 5.2


def is_accident(diagnosis: str | None) -> bool | None:
    """Injury diagnoses count as accidents for clause 3.1. None = cannot tell."""
    d = squash(diagnosis or "")
    if not d:
        return None
    return any(k in d for k in ("fracture", "injury", "accident", "trauma", "burn", "dislocation", "wound"))


def listed_condition(plan: PlanRules, diagnosis: str | None, procedure: str | None) -> str | None:
    """The treatment named in clause 3.2 that this claim is for, if any. Dates play no part here."""
    diag, proc = squash(diagnosis or ""), squash(procedure or "")
    for cond in plan.specific_wait_conditions:
        key = squash(cond).rstrip("s")
        alias = {"kidneystone": ("kidneystone", "renalcalcul", "urolithiasis", "nephrolithiasis", "ureteriscalcul", "uretericcalcul"),
                 "kneereplacement": ("kneereplacement", "kneearthroplasty")}.get(key, (key,))
        if any(a in diag or a in proc for a in alias):
            return cond
    return None


def adjudicate(c: ClaimInput, m: Member, plan: PlanRules, rules: dict | None = None) -> dict:
    rules = rules or rules_for(c.admission)
    steps, review, cited, reasons = [], [], [], []

    def cite(clause: str):
        if clause not in cited:
            cited.append(clause)

    def step(code, title, clause, before, after, calc):
        steps.append({"code": code, "title": title, "clause": clause, "before": before, "after": after,
                      "deduction": before - after, "calculation": calc})

    treatment, daycare = detect_treatment(c, rules), is_daycare(c, rules)
    kind, kind_label = ("daycare", rules["daycare"]["label"]) if daycare else (treatment["id"], treatment["label"])
    lines = [{"index": i, "name": it["name"], "category": it["category"], "original": Decimal(it["amount"])}
             for i, it in enumerate(c.items)]
    item_sum = sum((ln["original"] for ln in lines), Decimal(0))
    billed = item_sum if lines else (c.total_billed or Decimal(0))

    # -- what we cannot decide without a person ----------------------------------------------------
    if not lines:
        review.append("No bill line items could be read, so nothing can be calculated.")
    if not c.admission:
        review.append("Admission date is missing; waiting periods cannot be checked.")
    if not c.discharge:
        review.append("Discharge date is missing.")
    if not c.diagnosis:
        review.append("Diagnosis is missing; waiting periods and sub-limits cannot be checked.")

    if daycare:
        text = squash(c.diagnosis or "") + "|" + squash(c.procedure or "")
        named = next((n for n, words in rules["daycare"]["listed"].items() if any(w in text for w in words)), None)
        if named:
            kind_label += f": {named}"
        else:
            review.append("Day-care claim, but the treatment is not one of the listed day-care procedures. Confirm that it is covered without a 24-hour stay.")
        if c.admission and c.discharge and (c.discharge - c.admission).days > 1:
            review.append(f"The discharge summary says day care, but the dates are {(c.discharge - c.admission).days} days apart. Confirm the claim type.")

    # -- 1. eligibility ------------------------------------------------------------------------------
    not_payable = None  # (clause, reason, calculation)
    if c.admission:
        since = (c.admission - m.first_policy_start).days
        if since < 0:
            review.append(f"Admission {c.admission} is before the policy started on {m.first_policy_start}.")
            not_payable = ("3.1", "Admission before the first policy start date", f"{c.admission} < {m.first_policy_start}")
        elif since < plan.initial_wait_days:
            if is_accident(c.diagnosis):
                cite("3.1")
                review.append("Admission is inside the 30-day initial waiting period but the diagnosis is an injury; "
                              "clause 3.1 does not apply to accidents. Confirm the cause of injury.")
            else:
                not_payable = ("3.1", f"Initial {plan.initial_wait_days}-day waiting period",
                               f"admission {c.admission} is day {since} after policy start {m.first_policy_start}; "
                               f"{plan.initial_wait_days} days required")
        if not not_payable:
            if cond := listed_condition(plan, c.diagnosis, c.procedure):
                until = add_months(m.first_policy_start, plan.specific_wait_months)
                if c.admission < until:
                    not_payable = ("3.2", f"{plan.specific_wait_months}-month waiting period for {cond}",
                                   f"cover for {cond} starts {until}; admission was {c.admission}")
    for ex in EXCLUDED:
        if ex in squash(c.diagnosis or "") + squash(c.procedure or ""):
            not_payable = not_payable or ("5.2", "Excluded treatment", f"diagnosis/procedure reads: {c.diagnosis}")
            review.append("Exclusion 5.2 matched on the diagnosis text. Confirm before rejecting.")

    # -- 2-4. line by line ---------------------------------------------------------------------------
    pct = plan.room_limit[c.room_type]
    if plan.room_limit["basis"] == "pct_sum_insured":
        limit = m.sum_insured * pct / HUNDRED
        limit_txt = f"{pct}% of sum insured {inr(m.sum_insured)} = {inr(limit)}/day"
    else:
        limit, limit_txt = pct, f"{inr(pct)}/day"
    limit_txt += " (ICU)" if c.room_type == "icu" else " (normal room)"
    room_items = [ln for ln in lines if ln["category"] == "room_rent"]
    days = c.room_days
    if daycare:
        pass  # there is no room stay, so the limit in 4.1 and the proportion in 4.2 are not used
    elif room_items and not c.room_rate and c.admission and c.discharge and (c.discharge - c.admission).days > 0:
        days = days or (c.discharge - c.admission).days
        c.room_rate = sum(ln["original"] for ln in room_items) / days
        review.append(f"Room rent per day was not readable; derived as {inr(c.room_rate)} from the room rent line over {days} days.")
    elif room_items and not c.room_rate:
        review.append("Room rent per day could not be established; the room limit was not applied.")
    if c.room_rate and days and room_items and not daycare:
        charged = sum(ln["original"] for ln in room_items)
        if abs(charged - c.room_rate * days) > 1:
            review.append(f"Room rent line {inr(charged)} differs from {inr(c.room_rate)} x {days} days.")
    over = bool(c.room_rate and c.room_rate > limit) and not daycare
    ratio = limit / c.room_rate if over else Decimal(1)

    for ln in lines:
        a, cat = ln["original"], ln["category"]
        if cat == "non_payable":
            allowed, rule, clause = Decimal(0), "non_payable_item", "5.1"
            calc, why = f"{inr(a)} x 0 = ₹0", f"“{ln['name']}” is on the policy's list of items that are not payable."
        elif cat == "room_rent" and over:
            allowed, rule, clause = rupee(min(a, limit * days) if days else a * ratio), "room_rent_limit", "4.1"
            calc = f"min({inr(a)}, {inr(limit)} x {days} days) = {inr(allowed)}" if days else f"{inr(a)} x {inr(limit)}/{inr(c.room_rate)}"
            why = f"Room charged at {inr(c.room_rate)}/day; the limit is {limit_txt}."
        elif cat in PROPORTIONATE and over:
            allowed, rule, clause = rupee(a * ratio), "proportionate_deduction", "4.2"
            calc = f"{inr(a)} x {inr(limit)} / {inr(c.room_rate)} = {inr(allowed)}"
            why = "Room rent is above the limit, so this head is paid in the same proportion."
        else:
            allowed, rule, clause = rupee(a), "covered", "2.1"
            calc, why = f"{inr(a)} in full", "Covered day-care expense; the room rent limit does not apply." if daycare else "Covered in-patient expense; no limit applies."
            if cat == "unknown":
                rule = "unrecognised_item"
                why = "This item is not named in the policy. It is included in full until an officer decides."
                review.append(f"Line item “{ln['name']}” ({inr(a)}) is not a recognised category. No deduction was made.")
        if clause != "2.1":
            cite(clause)
        ln.update(eligible=Decimal(0) if cat == "non_payable" else a, allowed=allowed, deduction=a - allowed,
                  rule=rule, clause=clause, calculation=calc, explanation=why)

    def total(k, pred=lambda _: True):
        return sum((ln[k] for ln in lines if pred(ln)), Decimal(0))

    non_payable = total("deduction", lambda l: l["rule"] == "non_payable_item")
    room_ded = total("deduction", lambda l: l["rule"] == "room_rent_limit")
    prop_ded = total("deduction", lambda l: l["rule"] == "proportionate_deduction")
    run = item_sum
    for code, title, clause, amt, calc in (
        ("non_payable", "Non-payable items", "5.1", non_payable, "sum of items listed in clause 5.1"),
        ("room_rent", "Room rent above limit", "4.1", room_ded, f"limit {limit_txt}"),
        ("proportionate", "Proportionate deduction", "4.2", prop_ded,
         f"heads paid at {inr(limit)} / {inr(c.room_rate)} = {(ratio * 100).quantize(Decimal('0.01'))}%" if over else ""),
    ):
        if amt:
            step(code, title, clause, run, run - amt, calc)
            run -= amt

    # -- 5. sub-limit --------------------------------------------------------------------------------
    sub_ded = Decimal(0)
    if treatment.get("sub_limit_clause") == "4.3":
        cap = plan.cataract_limit
        if run > cap:
            cite("4.3")
            step("sub_limit", "Cataract sub-limit", "4.3", run, cap, f"min({inr(run)}, {inr(cap)} per eye)")
            sub_ded, run = run - cap, cap
            reasons.append(f"Cataract sub-limit {inr(cap)} (clause 4.3)")
        if "both" in squash(c.diagnosis or "") or "bilateral" in squash((c.diagnosis or "") + (c.procedure or "")):
            review.append("Documents mention both eyes; the sub-limit is per eye and was applied once.")

    # -- 6. sum insured ------------------------------------------------------------------------------
    si_ded = Decimal(0)
    if run > m.sum_insured:
        cite("1.3")
        step("sum_insured", "Sum insured", "1.3", run, m.sum_insured, f"min({inr(run)}, {inr(m.sum_insured)})")
        si_ded, run = run - m.sum_insured, m.sum_insured
        reasons.append(f"Capped at sum insured {inr(m.sum_insured)} (clause 1.3)")

    # -- 7. co-payment ---------------------------------------------------------------------------------
    copay_pct, copay_why, copay_ded, copay_parts = Decimal(0), "", Decimal(0), []
    age = age_on(m.date_of_birth, c.admission) if m.date_of_birth and c.admission else m.age
    if plan.copay_percent:
        if plan.copay_min_age is None:
            copay_pct, copay_why = plan.copay_percent, "applies to every admissible claim"
        elif age is None:
            review.append("Age at admission is unknown; the age-based co-payment could not be tested.")
        elif age >= plan.copay_min_age:
            copay_pct, copay_why = plan.copay_percent, f"insured is {age} at admission ({plan.copay_min_age} or above)"
    if copay_pct:
        copay_parts.append({"percent": copay_pct, "clause": "6.1", "why": copay_why.replace("applies to", "for")})
    copay_reason = f"Co-pay {copay_pct}% (clause 6.1)"
    if (extra := rules["non_network_copay"]) and c.network is None:
        review.append(f"It is not known whether this hospital is in Starr's network. The {extra['percent']}% co-pay for a hospital outside the network is not included. Set the hospital's status before paying.")
    elif extra and c.network is False:
        more, cap = Decimal(extra["percent"]), Decimal(rules["copay_cap_percent"])
        copay_parts.append({"percent": more, "clause": extra["clause"], "why": "hospital outside Starr's network"})
        parts = " + ".join(f"{p['percent']}% {p['why']} (clause {p['clause']})" for p in copay_parts)
        copay_pct = min(copay_pct + more, cap)
        copay_why = parts + (f", limited to {cap}%" if sum(p["percent"] for p in copay_parts) > cap else "")
        copay_reason = f"Co-pay {copay_pct}%: {copay_why}"
    if copay_pct and run:
        after = rupee(run * (HUNDRED - copay_pct) / HUNDRED)
        for p in copay_parts:
            cite(p["clause"])
        step("copay", f"Co-payment {copay_pct}%", copay_parts[0]["clause"], run, after, f"{inr(run)} x {HUNDRED - copay_pct}% = {inr(after)}; {copay_why}")
        copay_ded, run = run - after, after
        reasons.append(copay_reason)

    payable = run
    if not_payable:
        clause, title, calc = not_payable
        cited[:] = [clause]
        step("not_payable", title, clause, payable, Decimal(0), calc)
        payable = Decimal(0)
        reasons = [f"{title} (clause {clause})"]

    # -- decision ----------------------------------------------------------------------------------------
    tolerance = Decimal(str(rules["non_payable_tolerance_percent"]))
    only_minor = bool(item_sum) and payable == item_sum - non_payable and non_payable * HUNDRED <= item_sum * tolerance
    critical = [r for r in review if "missing" in r or "No bill line" in r]
    if c.fraud_flags:
        decision = "query"
        reasons.insert(0, "Suspicious or inconsistent documents (clause 7.4)")
    elif critical:
        decision = "query"
        reasons.insert(0, "Required information is missing")
    elif payable == 0:
        decision = "reject"
    elif payable == item_sum or only_minor:
        decision = "approve"
    else:
        decision = "partial"
    if room_ded:
        reasons.append(f"Room rent limited to {limit_txt} (clause 4.1)")
    if prop_ded:
        reasons.append("Associated charges reduced in proportion (clause 4.2)")
    if non_payable and not not_payable:
        reasons.append(f"Non-payable items {inr(non_payable)} (clause 5.1)")
    if decision == "approve" and non_payable:
        reasons.append(f"Only incidental non-payables ({(non_payable * HUNDRED / item_sum).quantize(Decimal('0.1'))}% of the bill), so treated as approval")
    if rules["daycare"]:
        reasons.insert(0, f"Claim type: {kind_label}. No room rent limit or proportionate deduction (clause {rules['daycare']['clause']})" if daycare else "Claim type: Inpatient")

    return {
        "decision": decision, "payable_amount": payable, "claim_type": kind, "claim_type_label": kind_label, "treatment": treatment["id"],
        "network": {"in_network": c.network, "used": bool(rules["non_network_copay"])},
        "rules_version": rules["version"], "plan": m.plan, "age_at_admission": age,
        "summary": {
            "total_billed": billed, "stated_total": c.total_billed, "line_item_total": item_sum,
            "eligible_amount": item_sum - non_payable, "non_payable": non_payable, "room_rent_deduction": room_ded,
            "proportionate_deduction": prop_ded, "sub_limit_deduction": sub_ded, "sum_insured_deduction": si_ded,
            "copay_percent": copay_pct, "copay_parts": copay_parts, "copay_deduction": copay_ded, "final_payable": payable,
        },
        "room": {"type": c.room_type, "rate": c.room_rate, "days": days, "limit_per_day": limit, "limit_text": limit_txt,
                 "applies": not daycare, "over_limit": over, "ratio": ratio.quantize(Decimal("0.0001"))},
        "lines": lines, "steps": steps, "reasons": reasons, "clauses": sorted(cited),
        "investigation_clause": "7.4" if c.fraud_flags else None, "review": review,
        "needs_review": bool(review) or bool(c.fraud_flags),
    }


def jsonable(x):
    if isinstance(x, Decimal):
        return int(x) if x == x.to_integral_value() else float(x)
    if isinstance(x, date):
        return x.isoformat()
    if isinstance(x, dict):
        return {k: jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    return x
