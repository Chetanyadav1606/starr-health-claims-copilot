from datetime import date
from decimal import Decimal as D

import pytest

from app.services.adjudication.engine import ClaimInput, Member, adjudicate, inr, load_rules, rules_for
from app.services.policy.catalog import PolicyParseError, get_catalog, load_plan, search_clauses

CAT = get_catalog()


def member(plan="FAMILY", si=500000, start=date(2022, 1, 1), dob=date(1985, 1, 1)):
    return Member(plan, "Test Person", dob, None, D(si), start)


def claim(items, rate=4000, days=2, diagnosis="Dengue fever", adm=date(2026, 10, 10), **kw):
    lines = [{"name": n, "category": c, "amount": D(a)} for n, c, a in items]
    return ClaimInput(diagnosis=diagnosis, procedure=kw.pop("procedure", None), admission=adm, discharge=kw.pop("discharge", date(2026, 10, 12)),
                      room_type=kw.pop("room_type", "normal"), room_rate=D(rate) if rate else None, room_days=days,
                      total_billed=sum((i["amount"] for i in lines), D(0)), items=lines, **kw)


def run(c, m, rules=None):
    return adjudicate(c, m, CAT[m.plan], rules)


ROOM = ("room rent", "room_rent", 8000)
PH = ("pharmacy", "pharmacy", 10000)


# ---- parameters come from the wording ----------------------------------------------------------------
def test_limits_are_read_from_wording():
    assert CAT["SMART"].room_limit == {"basis": "pct_sum_insured", "normal": D(1), "icu": D(2)}
    assert (CAT["FAMILY"].room_limit["normal"], CAT["SENIOR"].room_limit["icu"]) == (D(6000), D(10000))
    assert [CAT[p].cataract_limit for p in ("SMART", "FAMILY", "SENIOR")] == [40000, 35000, 30000]
    assert (CAT["SMART"].copay_percent, CAT["SMART"].copay_min_age) == (10, 61)
    assert (CAT["SENIOR"].copay_percent, CAT["SENIOR"].copay_min_age, CAT["FAMILY"].copay_percent) == (20, None, 0)
    assert len(CAT["SMART"].non_payable) == 8


def test_cross_reference_does_not_split_a_clause():
    assert "limit in 4.1, room rent is paid up to the limit" in CAT["SMART"].clauses["4.2"].text
    assert CAT["SMART"].clauses["7.2"].text == "The company may seek further documents."


def test_unreadable_wording_fails_loudly(tmp_path):
    import pymupdf
    d = pymupdf.open(); d.new_page().insert_text((50, 50), "Some other document"); d.save(tmp_path / "x.pdf")
    with pytest.raises(PolicyParseError):
        load_plan("X", tmp_path / "x.pdf")


def test_search_finds_clause_with_page():
    hit = search_clauses("cataract sub-limit", "SMART")[0]
    assert hit["clause"] in ("4.3", "3.2") and hit["page"] == 1 and hit["boxes"]


# ---- rules ---------------------------------------------------------------------------------------------
def test_within_limits_is_approved_in_full():
    r = run(claim([ROOM, PH]), member())
    assert (r["decision"], r["payable_amount"], r["steps"], r["clauses"]) == ("approve", 18000, [], [])


def test_room_cap_and_proportionate_deduction_round_per_line():
    # 10,800/day against 6,000: ratio 0.5556. 3200 -> 1778 and 4800 -> 2667 (rounded line by line)
    r = run(claim([("room rent", "room_rent", 43200), ("nursing charges", "nursing", 3200), ("doctor visit charges", "doctor_visit", 4800), PH], 10800, 4), member())
    assert [ln["allowed"] for ln in r["lines"]] == [24000, 1778, 2667, 10000]
    assert (r["decision"], r["payable_amount"], r["clauses"]) == ("partial", 38445, ["4.1", "4.2"])


def test_unreduced_heads_stay_whole():
    items = [("room rent", "room_rent", 20000)] + [(k, k, 1000) for k in ("pharmacy", "implants", "consumables", "diagnostics", "surgeon", "ot", "anaesthetist")]
    r = run(claim(items, 10000, 2), member())
    assert {ln["name"]: int(ln["allowed"]) for ln in r["lines"][1:]} == dict(pharmacy=1000, implants=1000, consumables=1000, diagnostics=1000, surgeon=600, ot=600, anaesthetist=600)


def test_smart_room_limit_uses_sum_insured_and_icu_doubles():
    assert run(claim([("room rent", "room_rent", 12000)], 6000, 2), member("SMART"))["room"]["limit_per_day"] == 5000
    r = run(claim([("room rent", "room_rent", 12000)], 6000, 2, room_type="icu"), member("SMART"))
    assert r["room"]["limit_per_day"] == 10000 and r["decision"] == "approve"


def test_rent_exactly_at_limit_is_not_reduced():
    assert run(claim([("room rent", "room_rent", 12000)], 6000, 2), member())["steps"] == []


def test_cataract_cap_then_copay():
    c = claim([ROOM, ("surgeon fees", "surgeon", 40000), ("implants", "implants", 30000)], diagnosis="Cataract")
    r = run(c, member("SENIOR"))
    assert r["payable_amount"] == 24000 and [s["code"] for s in r["steps"]] == ["sub_limit", "copay"] and r["clauses"] == ["4.3", "6.1"]


@pytest.mark.parametrize("dob,expected", [(date(1965, 10, 10), 16200), (date(1965, 10, 11), 18000)])
def test_smart_copay_starts_on_61st_birthday(dob, expected):
    assert run(claim([ROOM, PH]), member("SMART", dob=dob))["payable_amount"] == expected


@pytest.mark.parametrize("adm,decision", [(date(2026, 10, 30), "reject"), (date(2026, 10, 31), "approve")])
def test_initial_waiting_period_boundary(adm, decision):
    r = run(claim([ROOM, PH], adm=adm, discharge=date(2026, 11, 2)), member(start=date(2026, 10, 1)))
    assert r["decision"] == decision and (r["clauses"] == ["3.1"]) == (decision == "reject")


def test_accident_is_exempt_from_initial_wait_but_reviewed():
    r = run(claim([ROOM, PH], diagnosis="Fracture of radius"), member(start=date(2026, 10, 1)))
    assert r["decision"] == "approve" and r["needs_review"]


@pytest.mark.parametrize("dx", ["Cataract", "Inguinal hernia", "Kidney stones", "Hysterectomy", "Renal calculus"])
def test_specific_waiting_period(dx):
    assert run(claim([ROOM, PH], diagnosis=dx), member(start=date(2024, 10, 11)))["decision"] == "reject"
    assert run(claim([ROOM, PH], diagnosis=dx), member(start=date(2024, 10, 10)))["decision"] != "reject"


def test_incidental_non_payables_still_approve_but_large_ones_do_not():
    assert run(claim([PH, ("gloves", "non_payable", 200)]), member())["decision"] == "approve"
    r = run(claim([PH, ("toiletries", "non_payable", 1500)]), member())
    assert (r["decision"], r["payable_amount"], r["clauses"]) == ("partial", 10000, ["5.1"])


def test_sum_insured_caps_before_copay():
    r = run(claim([("surgeon fees", "surgeon", 400000)]), member("SENIOR", si=300000))
    assert r["payable_amount"] == 240000 and "1.3" in r["clauses"]


def test_unknown_item_is_never_deducted_and_goes_to_review():
    r = run(claim([PH, ("ward sundries", "unknown", 900)]), member())
    assert r["payable_amount"] == 10900 and r["needs_review"]


def test_fraud_flag_turns_into_query_and_keeps_the_calculation():
    r = run(claim([ROOM, PH], fraud_flags=["total_mismatch"]), member())
    assert (r["decision"], r["payable_amount"], r["investigation_clause"]) == ("query", 18000, "7.4")


def test_missing_admission_date_is_a_query_not_a_guess():
    assert run(claim([ROOM, PH], adm=None), member())["decision"] == "query"


def test_deductions_reconcile_to_the_rupee():
    r = run(claim([("room rent", "room_rent", 30001), ("nursing charges", "nursing", 3333), PH, ("gloves", "non_payable", 777)], 15000, 2, diagnosis="Cataract"), member("SENIOR"))
    s = r["summary"]
    parts = sum(s[k] for k in ("non_payable", "room_rent_deduction", "proportionate_deduction", "sub_limit_deduction", "sum_insured_deduction", "copay_deduction"))
    assert s["line_item_total"] - parts == s["final_payable"] == r["payable_amount"]


# ---- change request M7: rules by admission date, day-care, hospitals outside the network ----------------------
NEW, OLD = date(2027, 1, 1), date(2026, 12, 31)
WARD = [("room rent", "room_rent", 9000), ("nursing charges", "nursing", 3000), ("OT charges", "ot", 12000), ("pharmacy", "pharmacy", 4000)]


def m7(items=WARD, adm=NEW, stay=0, network=True, rate=9000, days=1, diagnosis="Gastric ulcer", procedure="Endoscopy", **kw):
    return claim(items, rate, days, diagnosis, adm, procedure=procedure, discharge=date.fromordinal(adm.toordinal() + stay), network=network, **kw)


def test_the_admission_date_picks_the_rule_set():
    assert [rules_for(d)["version"] for d in (None, date(2020, 1, 1), OLD, NEW, date(2027, 8, 1))] == ["2026.12-base"] * 3 + ["2027.01-M7"] * 2
    assert load_rules()[1]["non_payable_tolerance_percent"] == load_rules()[0]["non_payable_tolerance_percent"]


def test_cut_off_31_december_keeps_the_old_rules():
    """Same day-care claim at a hospital outside the network, one day apart. 9,000/day against 6,000: two thirds is paid."""
    old, new = (run(m7(adm=d, network=False, says_daycare=True), member()) for d in (OLD, NEW))
    assert (old["claim_type"], old["payable_amount"], old["clauses"], old["rules_version"]) == ("surgical", 20000, ["4.1", "4.2"], "2026.12-base")
    assert (new["claim_type"], new["payable_amount"], new["clauses"], new["rules_version"]) == ("daycare", 23800, ["1.2"], "2027.01-M7")
    assert not any("network" in r or "Claim type" in r for r in old["reasons"] + old["review"])


@pytest.mark.parametrize("stay,says,kind", [(0, False, "daycare"), (1, True, "daycare"), (0, True, "daycare"), (1, False, "surgical")])
def test_day_care_by_wording_or_by_same_date(stay, says, kind):
    r = run(m7(stay=stay, says_daycare=says), member())
    assert r["claim_type"] == kind and r["payable_amount"] == (28000 if kind == "daycare" else 20000)
    assert r["reasons"][0].startswith("Claim type: Day-care: endoscopic procedure" if kind == "daycare" else "Claim type: Inpatient")


def test_day_care_still_has_non_payables_and_copay():
    r = run(m7(WARD + [("gloves", "non_payable", 2000)]), member("SENIOR"))
    assert (r["payable_amount"], r["clauses"], r["decision"]) == (22400, ["5.1", "6.1"], "partial")


def test_day_care_still_has_the_cataract_limit():
    r = run(m7([("surgeon fees", "surgeon", 45000), ("implants", "implants", 10000)], diagnosis="Cataract", network=False), member("SENIOR"))
    assert r["claim_type"] == "daycare" and [s["code"] for s in r["steps"]] == ["sub_limit", "copay"]
    assert (r["payable_amount"], r["clauses"]) == (21000, ["1.2", "4.3", "6.1"])  # 30,000 less 30%


@pytest.mark.parametrize("dx,start,clause", [("Kidney stones", date(2025, 6, 1), "3.2"), ("Gastritis", date(2026, 12, 20), "3.1")])
def test_day_care_still_has_waiting_periods(dx, start, clause):
    r = run(m7(diagnosis=dx, network=False), member(start=start))
    assert (r["decision"], r["payable_amount"], r["clauses"]) == ("reject", 0, [clause])


def test_unlisted_day_care_and_long_stays_are_shown_to_an_officer():
    r = run(m7(diagnosis="Dengue fever", procedure="Medical management", stay=3, says_daycare=True), member())
    assert r["claim_type"] == "daycare" and r["payable_amount"] == 28000 and len(r["review"]) == 2


FIFTY = [("pharmacy", "pharmacy", 50000)]


@pytest.mark.parametrize("plan,dob,network,percent,payable", [
    ("SENIOR", date(1955, 1, 1), False, 30, 35000),  # the example in the change request: 20 + 15, limited to 30
    ("SENIOR", date(1955, 1, 1), True, 20, 40000), ("FAMILY", date(1985, 1, 1), False, 15, 42500), ("FAMILY", date(1985, 1, 1), True, 0, 50000),
    ("SMART", date(1966, 1, 1), False, 25, 37500), ("SMART", date(1966, 1, 2), False, 15, 42500), ("SMART", date(1966, 1, 1), True, 10, 45000)])
def test_copay_outside_the_network(plan, dob, network, percent, payable):
    r = run(m7(FIFTY, stay=2, rate=None, network=network, diagnosis="Dengue fever"), member(plan, dob=dob))
    assert (r["summary"]["copay_percent"], r["payable_amount"], r["summary"]["copay_deduction"]) == (percent, payable, 50000 - payable)
    assert ("1.2" in r["clauses"]) == (network is False)


def test_network_copay_comes_after_every_other_deduction():
    # room 9,000 of which 6,000 is paid; linked charges at two thirds; gloves not payable; then 15%
    r = run(m7(WARD + [("gloves", "non_payable", 500)], stay=1, network=False), member())
    assert [s["code"] for s in r["steps"]] == ["non_payable", "room_rent", "proportionate", "copay"] and r["payable_amount"] == 17000


def test_unknown_network_is_asked_not_assumed():
    r = run(m7(FIFTY, network=None), member())
    assert r["payable_amount"] == 50000 and r["needs_review"] and "not known" in " ".join(r["review"])
    assert run(m7(FIFTY, adm=OLD, stay=2, rate=None, network=None, diagnosis="Dengue fever"), member())["review"] == []


def test_indian_grouping():
    assert [inr(x) for x in (0, 999, 1000, 123456, 12345678)] == ["₹0", "₹999", "₹1,000", "₹1,23,456", "₹1,23,45,678"]


# ---- language model as second reader ---------------------------------------------------------------------
@pytest.mark.parametrize("reply,status,agrees", [
    ('{"answer":"yes","quote":"Treatment of cataract, inguinal hernia","why":"x"}', "read", True),
    ('{"answer":"no","quote":"Treatment of cataract, inguinal hernia","why":"x"}', "read", False),
    ('{"answer":"unclear","quote":"Treatment of cataract, inguinal hernia","why":"x"}', "read", None),
    ('{"answer":"yes","quote":"Cataract is never covered by this policy","why":"x"}', "quote_rejected", None),
    ('{"answer":"yes","quote":"","why":"x"}', "quote_rejected", None),
    ("not json", "no_answer", None), ("[]", "no_answer", None)])
def test_model_reading_needs_a_real_quote_and_is_compared_with_the_rules(monkeypatch, reply, status, agrees):
    from app.services.policy import reader
    reader._cached.cache_clear()
    monkeypatch.setattr(reader.llm, "chat", lambda *a, **k: reply)
    r = reader.read_clause("3.2", CAT["SMART"].clauses["3.2"].text, "Diagnosis: Cataract.", True)
    assert (r["status"], r["agrees"]) == (status, agrees)


def test_model_reading_is_advice_only():
    """The engine takes no model input at all, and a disagreement asks for review without touching the amount."""
    from app.services.adjudication.engine import jsonable
    from app.services.policy.interpret import interpretations
    m = member()
    adj = jsonable(run(claim([ROOM, PH]), m))
    x = {"fields": {"diagnosis": {"value": "Dengue fever", "confidence": .9}, "admission_date": {"value": "2026-10-10", "confidence": .9}}, "line_items": []}
    adj["ai_review"] = {"model": "m", "items": {}, "readings": [{"clause": "3.2", "status": "read", "question": "?", "answer": "yes", "quote": "q", "why": "w", "agrees": False}]}
    before = adj["payable_amount"]
    i = next(i for i in interpretations(x, adj, {"plan": "FAMILY", "first_policy_start_date": "2022-01-01"}) if i["clause"] == "3.2")
    assert i["needs_review"] and i["applies"] is False and i["model"]["agrees"] is False and adj["payable_amount"] == before


def test_unreachable_model_is_an_error_and_is_not_remembered(monkeypatch):
    from app.services.policy import reader
    reader._cached.cache_clear()
    text = CAT["SMART"].clauses["3.2"].text
    monkeypatch.setattr(reader.llm, "chat", lambda *a, **k: None)
    with pytest.raises(ConnectionError):
        reader.read_clause("3.2", text, "Diagnosis: Cataract.", True)
    monkeypatch.setattr(reader.llm, "chat", lambda *a, **k: '{"answer":"yes","quote":"Treatment of cataract"}')
    assert reader.read_clause("3.2", text, "Diagnosis: Cataract.", True)["agrees"]


def test_rules_view_answers_the_medical_question_without_dates():
    from app.services.policy.reader import rules_view
    x = lambda d, p="": {"fields": {"diagnosis": {"value": d}, "procedure": {"value": p}}}  # noqa: E731
    assert [rules_view(CAT["SMART"], x("Kidney stones"), c) for c in ("3.1", "3.2", "5.2")] == [False, True, False]
    assert [rules_view(CAT["SMART"], x("Fracture of radius"), c) for c in ("3.1", "3.2", "5.2")] == [True, False, False]
    assert rules_view(CAT["SMART"], x("Deviated nose", "Cosmetic rhinoplasty"), "5.2")


def test_a_disagreement_must_survive_a_second_question(monkeypatch):
    from app.services.policy import reader
    text = CAT["SMART"].clauses["5.2"].text
    say = lambda a: '{"answer":"%s","quote":"Cosmetic treatment, self-inflicted injury","why":"w"}' % a  # noqa: E731
    for second, answer, agrees in (("no", "unclear", None), ("yes", "yes", False)):
        reader._cached.cache_clear()
        replies = iter([say("yes"), say(second)])
        monkeypatch.setattr(reader.llm, "chat", lambda *a, **k: next(replies))
        r = reader.read_clause("5.2", text, "Diagnosis: Cataract.", False)
        assert (r["answer"], r["agrees"]) == (answer, agrees)


def test_reader_tries_again_after_the_model_was_away(monkeypatch):
    import queue
    import threading
    from app.services.policy import reader
    calls, stop = [], threading.Event()

    def review(cid):
        calls.append(cid)
        if len(calls) == 1:
            raise ConnectionError
        stop.set()

    monkeypatch.setattr(reader, "_todo", queue.Queue())
    monkeypatch.setattr(reader, "_stop", stop)
    monkeypatch.setattr(reader, "RETRY_SECONDS", 0)
    monkeypatch.setattr(reader, "_busy", lambda: False)
    monkeypatch.setattr(reader, "review", review)
    reader._todo.put("C1")
    reader._loop()
    assert calls == ["C1", "C1"]
