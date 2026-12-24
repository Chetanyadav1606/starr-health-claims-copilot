from decimal import Decimal as D

import pytest

from app.services.extraction.merge import merge
from app.services.extraction.ocr import Line, PageOCR
from app.services.extraction.parse import categorise, classify, parse_document, parse_file, parse_room, respace, says_day_care
from app.services.extraction.text import name_matches, parse_amount, parse_date
from app.services.fraud.checks import bill_fingerprint, blocking, run_checks

MEMBER = {"member_name": "Asha Iyer", "age": 40, "date_of_birth": "1986-03-01", "plan": "FAMILY"}


def page(rows, conf=0.97):
    """rows: list of [(x, text), ...]"""
    lines = [Line(t, conf, [x / 1000, i * 0.03, x / 1000 + 0.2, i * 0.03 + 0.02], x, 40.0 * i + (x % 7), 24) for i, r in enumerate(rows) for x, t in r]
    return PageOCR(1, 1000, 1500, 0, lines)


def bill(no="TST/2026/11111", name="Asha lyer", adm="2026-10-04", dis="2026-10-07", total="16,650.00", age="40/F", pharmacy="4,000.00", conf=0.97):
    return [page([[(60, "Test Hospital")], [(60, "GSTIN27AAACS1111Q1Z5")], [(60, "FINALBILL/INVOICE")], [(60, "Bill No:"), (300, no)], [(60, "Patient:"), (300, name)],
                  [(60, "Age/ Sex:"), (300, age)], [(60, "Admitted:"), (300, adm)], [(60, "Discharged:"), (300, dis)], [(60, "Room:"), (300, "Singleroom@Rs4,000/dayx3")],
                  [(60, "Particulars"), (900, "Amount(Rs)")], [(60, "Roomrent"), (900, "12,000.00")], [(60, "Pharmacy"), (900, pharmacy)], [(60, "Diagnostics"), (900, "400.00")],
                  [(60, "Gloves"), (900, "250.00")], [(60, "TOTAL"), (900, total)], [(60, "Authorised signatory")]], conf)]


def summary(name="Asha Iyer", adm="2026-10-04", dis="2026-10-07", age="40years"):
    return [page([[(60, "Test Hospital")], [(60, "DISCHARGESUMMARY")], [(60, "Name:"), (380, name)], [(60, "Age:"), (380, age)], [(60, "IP No:"), (380, "IP123456")],
                  [(60, "Date ofadmission:"), (380, adm)], [(60, "Date of discharge:"), (380, dis)], [(60, "Diagnosis:"), (380, "Acuteappendicitis(K35.8)")],
                  [(60, "Procedure:"), (380, "Medicalmanagement")], [(60, "Treating doctor:"), (380, "Dr.X")], [(60, "Course in hospital:")]])]


def build(*docs, member=MEMBER):
    return merge([(i, f"f{i}", parse_document(d)) for i, d in enumerate(docs)], member)


def flags(x, earlier=()):
    return {f["flag"]: f for f in run_checks(x, MEMBER, list(earlier))}


@pytest.mark.parametrize("s,v", [("4,800.00", "4800.00"), ("1.08.000.00", "108000.00"), ("Rs5o0,000", "500000"), ("30,000", "30000"), ("abc", None), ("", None)])
def test_amounts(s, v):
    assert parse_amount(s) == (D(v) if v else None)


@pytest.mark.parametrize("s,v", [("2026-10-04", "2026-10-04"), ("04/10/2026", "2026-10-04"), ("4 Oct 2026", "2026-10-04"), ("2026-13-40", None), ("soon", None)])
def test_dates(s, v):
    assert (parse_date(s).isoformat() if parse_date(s) else None) == v


def test_words_are_respaced_without_changing_letters():
    assert respace("Fractureofradius") == "Fracture of radius"
    assert respace("Zyxwvut") == "Zyxwvut"


@pytest.mark.parametrize("s,v", [("Day care", True), ("Admitted as DAY-CARE procedure", True), ("Admittedasdaycarepatient", True), ("Seen on day care basis", True), ("Daycare", True), ("Day care: Yes", True),
                                 ("Admitted to day care", True), ("Day care: No", False), ("Not a day-care case", False), ("Non day care", False), ("Day-to-day care explained", False), ("Mondaycare plan", False), ("5 day care", False), ("Daily care", False)])
def test_day_care_wording(s, v):
    assert says_day_care(s) is v


def test_day_care_is_read_from_the_discharge_summary_with_its_place():
    s = summary()
    s[0].lines.append(Line("Admission type: Day-care", 0.95, [0.1, 0.5, 0.4, 0.52], 60, 900, 24))
    f = build(bill(), s)["fields"]["day_care"]
    assert (f["document"], f["page"], f["box"]) == ("f1", 1, [0.1, 0.5, 0.4, 0.52])
    b = bill()
    b[0].lines.append(Line("Day-care", 0.95, [0.1, 0.5, 0.4, 0.52], 60, 900, 24))
    assert "day_care" not in build(b, summary())["fields"]


def test_item_categories():
    assert categorise("Dietchargesforattendant")[:2] == ("non_payable", "diet charges for attendant")
    assert categorise("Attendantcharges")[1] == "attendant charges"
    assert categorise("Robotic arm hire")[0] == "unknown"


def test_room_line_with_lost_multiply_sign():
    assert (parse_room("ICU@Rs5,400/day�2")["rate"], parse_room("ICU@Rs5,400/day�2")["room_type"], parse_room("Singleroom@Rs10,800/dayx4")["days"]) == (D(5400), "icu", 4)


def test_bill_and_summary_become_one_claim():
    x = build(bill(), summary())
    f = x["fields"]
    assert (f["patient_name"]["value"], f["diagnosis"]["value"], f["icd_code"]["value"]) == ("Asha Iyer", "Acute appendicitis", "K35.8")
    assert f["total_billed"]["value"] == 16650 and len(x["line_items"]) == 4 and not x["missing"]
    assert f["admission_date"]["status"] == "verified" and f["admission_date"]["box"] and f["admission_date"]["page"] == 1
    assert flags(x) == {}


def test_ocr_glyph_confusion_is_fixed_and_disclosed_but_other_names_are_not():
    n = build(bill())["fields"]["patient_name"]
    assert (n["value"], n["raw"]) == ("Asha Iyer", "Asha lyer") and n["normalised"]
    assert not name_matches("Asha Rao", "Asha Iyer")


def test_same_bill_scanned_twice_counts_once_even_if_ocr_differs():
    x = build(bill(), bill(no="T5T/2026/11117"), summary())
    assert x["fields"]["total_billed"]["value"] == 16650 and x["duplicate_documents"] == {"1": 0}


def test_two_different_bills_are_both_counted():
    assert build(bill(), bill(no="TST/2026/22222", pharmacy="5,000.00", total="17,650.00"))["fields"]["total_billed"]["value"] == 34300


def test_blank_page_is_unreadable_not_guessed():
    x = build([PageOCR(1, 10, 10, 0, [])])
    assert classify([PageOCR(1, 10, 10, 0, [])])[2] == "unreadable" and x["fields"] == {} and len(x["missing"]) == 6


def test_total_mismatch():
    fl = flags(build(bill(total="26,650.00"), summary()))["total_mismatch"]
    assert fl["category"] == "confirmed_inconsistency" and "₹10,000" in fl["explanation"]


def test_total_mismatch_on_a_poor_scan_does_not_block():
    fl = run_checks(build(bill(total="26,650.00", conf=0.6)), MEMBER, [])
    assert fl[0]["category"] == "unverified_anomaly" and blocking(fl) == []


def test_impossible_dates_and_disagreeing_dates():
    assert "before admission" in flags(build(bill(dis="2026-10-01"), summary(dis="2026-10-01")))["impossible_dates"]["explanation"]
    assert "different discharge" in flags(build(bill(), summary(dis="2026-10-09")))["impossible_dates"]["explanation"]


def test_identity_mismatch_name_and_age():
    assert "Asha Rao" in flags(build(bill(), summary(name="Asha Rao")))["name_age_mismatch"]["explanation"]
    assert "age 62" in flags(build(bill(), summary(age="62years")))["name_age_mismatch"]["explanation"]
    assert flags(build(bill(age="41/F"), summary())) == {}  # one year off is birthday rounding


def test_duplicate_bill_flags_the_later_claim():
    x = build(bill(), summary())
    fl = flags(x, [("OLD-1", bill_fingerprint(x))])["duplicate_bill"]
    assert fl["related_claims"] == ["OLD-1"] and fl["severity"] == "high"
    other = build(bill(no="TST/2026/99999", pharmacy="9,000.00", total="21,650.00"), summary())
    assert "duplicate_bill" not in flags(x, [("OLD-2", bill_fingerprint(other))])


def test_same_bill_number_with_changed_amounts_is_still_caught():
    fp = bill_fingerprint(build(bill(), summary()))
    fl = flags(build(bill(pharmacy="9,000.00", total="21,650.00"), summary()), [("OLD-1", fp)])["duplicate_bill"]
    assert fl["category"] == "suspicious_indicator"


def bundle(*docs):
    """All pages in one file, numbered as in a scanned PDF."""
    out = [p for d in docs for p in d]
    for n, p in enumerate(out, 1):
        p.page = n
    return out


def test_one_file_holding_several_documents_is_split_by_page():
    parts = parse_file(bundle(summary(), bill(), bill(no="TST/2026/22222", pharmacy="5,000.00", total="17,650.00")))
    assert [(p.doc_type, p.pages) for p in parts] == [("discharge_summary", [1]), ("bill", [2]), ("bill", [3])]
    x = merge([(0, "all.pdf", p) for p in parts], MEMBER)
    assert x["fields"]["total_billed"]["value"] == 34300 and x["fields"]["diagnosis"]["page"] == 1 and x["fields"]["bill_no"]["page"] == 2


def test_bill_that_runs_over_two_pages_is_one_bill():
    first = page([[(60, "Test Hospital")], [(60, "FINALBILL/INVOICE")], [(60, "GSTIN27AAACS1111Q1Z5")], [(60, "Bill No:"), (300, "TST/1")], [(60, "Bill Date:"), (300, "2026-10-07")],
                  [(60, "Particulars"), (900, "Amount(Rs)")], [(60, "Roomrent"), (900, "12,000.00")]])
    second = page([[(60, "Pharmacy"), (900, "4,000.00")], [(60, "TOTAL"), (900, "16,000.00")], [(60, "Authorised signatory")]])
    parts = parse_file(bundle([first], [second], summary()))
    assert [(p.doc_type, p.pages) for p in parts] == [("bill", [1, 2]), ("discharge_summary", [3])]
    x = merge([(0, "all.pdf", p) for p in parts], MEMBER)
    assert [i["page"] for i in x["line_items"]] == [1, 2] and x["fields"]["total_billed"]["stated_total"] == 16000


def test_repeat_scan_inside_a_bundle_counts_once_and_does_not_hide_the_file():
    x = merge([(0, "all.pdf", p) for p in parse_file(bundle(bill(), summary(), bill()))], MEMBER)
    assert x["bill_count"] == 1 and x["duplicate_documents"] == {}
