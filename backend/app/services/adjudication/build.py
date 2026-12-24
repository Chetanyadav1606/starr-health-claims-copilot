"""Bridge between the extraction record / core member record and the pure rules engine."""
from datetime import date
from decimal import Decimal

from ..policy.catalog import get_catalog
from .engine import ClaimInput, Member, adjudicate


def member_from_policy(p: dict) -> Member:
    return Member(plan=p["plan"], name=p["member_name"],
                  date_of_birth=date.fromisoformat(p["date_of_birth"]) if p.get("date_of_birth") else None,
                  age=p.get("age"), sum_insured=Decimal(p["sum_insured"]),
                  first_policy_start=date.fromisoformat(p["first_policy_start_date"]))


def claim_input(x: dict, fraud_flags: list[str], network: bool | None) -> ClaimInput:
    f = x["fields"]
    val = lambda k: f[k]["value"] if k in f else None  # noqa: E731
    dt = lambda k: date.fromisoformat(val(k)) if val(k) else None  # noqa: E731
    room = val("room") or {}
    tb = f.get("total_billed") or {}
    return ClaimInput(
        diagnosis=val("diagnosis"), procedure=val("procedure"), admission=dt("admission_date"), discharge=dt("discharge_date"),
        room_type=room.get("room_type", "normal"), room_rate=Decimal(str(room["rate"])) if room.get("rate") else None,
        room_days=room.get("days"), total_billed=Decimal(str(tb["stated_total"])) if tb.get("stated_total") is not None else None,
        items=[{"name": i["name"], "category": i["category"], "amount": Decimal(str(i["amount"]))} for i in x["line_items"]],
        fraud_flags=fraud_flags, says_daycare="day_care" in f, network=network)


def adjudicate_claim(x: dict, policy: dict, fraud_flags: list[str], network: bool | None = None, rules: dict | None = None) -> dict:
    catalog = get_catalog()
    if policy["plan"] not in catalog:
        raise ValueError(f"no policy wording loaded for plan {policy['plan']!r}")
    return adjudicate(claim_input(x, fraud_flags, network), member_from_policy(policy), catalog[policy["plan"]], rules)
