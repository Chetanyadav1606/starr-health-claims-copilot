"""End-to-end through HTTP: contract, processing, permissions, decisions. OCR and the core are replaced by fakes; nothing else is."""
import http.server
import threading
import time

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import decisions
from app.services.soap.client import SoapError
from app.workers import pipeline
from test_extraction_and_fraud import bill, summary

MEMBER = {"policy_number": "P-100", "plan": "FAMILY", "member_name": "Asha Iyer", "age": 40, "gender": "F", "date_of_birth": "1986-03-01",
          "sum_insured": 500000, "first_policy_start_date": "2022-01-01"}


def pdf(tag: str) -> bytes:
    d = pymupdf.open(); d.new_page().insert_text((50, 50), tag); return d.tobytes(no_new_id=True)


FILES = {"/new_bill.pdf": pdf("NEW-YEAR"), "/new_summary.pdf": pdf("NEW-SUMMARY"), "/bill.pdf": pdf("BILL"), "/summary.pdf": pdf("SUMMARY"), "/bad.pdf": pdf("BAD-TOTAL"), "/page.html": b"<html>no</html>"}


@pytest.fixture(scope="module")
def web():
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            b = FILES.get(self.path.split("?")[0])
            self.send_response(200 if b else 404); self.end_headers(); self.wfile.write(b or b"")
        def log_message(self, *a): pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


@pytest.fixture(scope="module")
def c():
    def fake_ocr(path, limit=None):
        with pymupdf.open(path) as d:
            t = d[0].get_text()
        new = dict(adm="2027-01-05", dis="2027-01-05")
        if "NEW" in t:
            return summary(**new) if "SUMMARY" in t else bill(no="TST/2027/1", pharmacy="4,500.00", total="17,150.00", **new)
        return summary() if "SUMMARY" in t else bill(no="TST/2026/77777", pharmacy="4,100.00", total="99,999.00") if "BAD" in t else bill()

    def fake_policy(number, cid=None):
        if number == "NOPE":
            raise SoapError("POLICY_NOT_FOUND", "x")
        return dict(MEMBER)
    mp = pytest.MonkeyPatch()
    mp.setattr(pipeline, "ocr_file", fake_ocr)
    mp.setattr(pipeline.soap, "get_policy", fake_policy)
    sent = []

    def fake_submit(cid, decision, amount, remarks, rid):
        sent.append((cid, decision, amount, rid))
        if len(sent) == 1:
            raise SoapError("SYSTEM_BUSY", "x")
        return {"ReferenceNumber": f"REF{len(sent)}", "Status": "ACCEPTED"}
    mp.setattr(decisions.client, "submit_decision", fake_submit)
    with TestClient(app) as client:
        client.sent = sent
        yield client
    mp.undo()


def wait(fn, ok, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        r = fn()
        if ok(r):
            return r
        time.sleep(0.05)
    raise AssertionError(f"timed out: {r}")


def login(c, who="tester"):
    c.cookies.clear()
    assert c.post("/api/auth/login", json={"username": who, "password": {"tester": "test-password-1", "boss": "test-password-2"}[who]}).status_code == 200


def evaluate(c, cid, files, policy="P-100", network=True):
    r = c.post("/api/eval/claims", json={"claim_id": cid, "policy_number": policy, "files": files, "network": network})
    assert r.status_code == 200 and list(r.json()) == ["status_url"]
    seen = c.get(r.json()["status_url"]).json()
    assert set(seen) == {"status", "result"} and (seen["status"] == "ready") == (seen["result"] is not None)
    return wait(lambda: c.get(r.json()["status_url"]).json(), lambda j: j["status"] in ("ready", "failed"))


# ---- the contract, exactly ---------------------------------------------------------------------------------
def test_contract_shape_without_login(c, web):
    c.cookies.clear()
    j = evaluate(c, "K-1", [f"{web}/bill.pdf?sig=1", f"{web}/summary.pdf"])
    assert j == {"status": "ready", "result": {"decision": "approve", "payable_amount": 16400, "fraud_flags": [], "fields": {
        "patient_name": "Asha Iyer", "admission_date": "2026-10-04", "discharge_date": "2026-10-07", "diagnosis": "Acute appendicitis", "total_billed": 16650},
        "claim_type": "inpatient"}}


def test_status_url_format(c, web):
    r = c.post("/api/eval/claims", json={"claim_id": "K-1", "policy_number": "P-100", "files": [f"{web}/bill.pdf?sig=2", f"{web}/summary.pdf"], "network": True})
    assert r.json() == {"status_url": "/api/eval/claims/status/K-1"}
    assert c.get("/api/eval/claims/status/K-1").json()["status"] == "ready"  # repeated request: not processed again


def test_fraud_is_reported_as_query(c, web):
    r = evaluate(c, "K-2", [f"{web}/bad.pdf", f"{web}/summary.pdf"])["result"]
    assert r["decision"] == "query" and r["fraud_flags"] == ["total_mismatch"]


def test_same_files_under_a_new_id_are_a_resubmission_but_a_shared_bill_is_a_duplicate(c, web):
    assert evaluate(c, "K-3", [f"{web}/bill.pdf", f"{web}/summary.pdf"])["result"]["fraud_flags"] == []
    assert evaluate(c, "K-4", [f"{web}/bill.pdf"])["result"]["fraud_flags"] == ["duplicate_bill"]


@pytest.mark.parametrize("cid,files,policy,network", [("F-1", ["/missing.pdf"], "P-100", True), ("F-2", ["/page.html"], "P-100", True), ("F-3", ["/bill.pdf"], "NOPE", True), ("F-4", [], "P-100", True), ("F-5", ["/missing.pdf"], "P-100", False)])
def test_failures_are_reported_not_invented(c, web, cid, files, policy, network):
    assert evaluate(c, cid, [web + f for f in files], policy, network) == {"status": "failed", "result": None}


def test_odd_ids_and_bad_input(c, web):
    assert evaluate(c, "a b/ü", [f"{web}/summary.pdf", f"{web}/bill.pdf"])["status"] == "ready"
    assert c.get("/api/eval/claims/status/unknown").status_code == 404
    assert c.post("/api/eval/claims", json={"claim_id": "x"}).status_code == 422


# ---- change request M7 through the contract ----
def test_network_false_means_outside_the_network_and_files_are_still_downloaded(c, web):
    new = [f"{web}/new_bill.pdf", f"{web}/new_summary.pdf"]
    outside, inside = evaluate(c, "N-1", new, network=False)["result"], evaluate(c, "N-2", new)["result"]
    assert (outside["claim_type"], outside["payable_amount"], outside["decision"]) == ("daycare", 14365, "partial")  # 16,900 less 15%
    assert (inside["claim_type"], inside["payable_amount"], inside["decision"]) == ("daycare", 16900, "approve")
    assert list(outside) == ["decision", "payable_amount", "fields", "fraud_flags", "claim_type"]
    r = evaluate(c, "N-3", [f"{web}/bill.pdf", f"{web}/summary.pdf"], network=False)["result"]  # admitted in 2026: today's rules
    assert (r["claim_type"], r["payable_amount"]) == ("inpatient", 16400)
    assert evaluate(c, "N-1", new)["result"]["payable_amount"] == 16900  # a changed answer is calculated again


def test_reprocessing_keeps_the_network_answer(c, web):
    login(c)
    evaluate(c, "N-4", [f"{web}/new_bill.pdf"], network=False)
    assert c.post("/api/claims/bulk", json={"ids": ["EVAL-N-4"], "action": "reprocess"}).json()["done"] == ["EVAL-N-4"]
    r = wait(lambda: c.get("/api/eval/claims/status/N-4").json(), lambda j: j["status"] == "ready")["result"]
    assert r["payable_amount"] == 14365


# ---- workbench ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/api/claims", "/api/claims/X", "/api/documents/1/pages/1.jpg", "/api/documents/1/original", "/api/audit", "/api/soap", "/api/dashboard", "/api/settings", "/api/claims/export.csv", "/api/policies"])
def test_everything_else_needs_a_login(c, path):
    c.cookies.clear()
    assert c.get(path).status_code == 401


def test_wrong_password_and_forged_token(c):
    c.cookies.clear()
    assert c.post("/api/auth/login", json={"username": "tester", "password": "nope"}).status_code == 401
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer eyJ1IjoiYm9zcyJ9.00"}).status_code == 401


def upload(c, cid, *names):
    r = c.post("/api/claims", data={"claim_id": cid, "policy_number": "P-100"}, files=[("files", (n.strip("/"), FILES[n], "application/pdf")) for n in names])
    if r.status_code == 201:
        wait(lambda: c.get(f"/api/claims/{cid}").json(), lambda j: j["status"] in ("ready", "failed"))
    return r


def test_upload_view_decide_submit_and_audit(c):
    login(c)
    assert upload(c, "U-1", "/bill.pdf", "/summary.pdf").status_code == 201
    assert upload(c, "U-1", "/bill.pdf").status_code == 409 and upload(c, "U-X", "/page.html").status_code == 422 and upload(c, "EVAL-K-1", "/bill.pdf").status_code == 422
    d = c.get("/api/claims/U-1").json()
    assert d["recommendation"] == "approve" and d["fraud"] == [] and any(i["clause"] == "5.1" and i["applies"] for i in d["interpretations"])
    assert c.get(f"/api/documents/{d['documents'][0]['id']}/pages/1.jpg").headers["content-type"] == "image/jpeg"
    post = lambda **b: c.post("/api/claims/U-1/decision", json=b)  # noqa: E731
    assert "reason" in post(action="reject").json()["detail"] and "between" in post(action="partial", amount=999999, reason="x" * 20).json()["detail"]
    assert post(action="partial", amount=15000, reason="Agreed tariff with hospital").status_code == 200
    s = wait(lambda: c.get("/api/claims/U-1").json()["decisions"][0], lambda x: x["soap_state"] == "failed")  # the core said BUSY to the end
    assert s["is_override"] and s["soap_reference"] is None
    c.post(f"/api/soap/submissions/{s['id']}/retry")
    s2 = wait(lambda: c.get("/api/claims/U-1").json()["decisions"][0], lambda x: x["soap_state"] == "confirmed")
    assert s2["soap_reference"] == "REF2" and c.sent[0][3] == c.sent[1][3]  # same RequestId on retry
    assert post(action="approve").status_code == 422  # decided: officers cannot change it
    acts = [h["action"] for h in c.get("/api/claims/U-1").json()["history"]]
    assert {"claim_created", "extracted", "adjudicated", "override", "core_submission_failed", "core_submission_confirmed"} <= set(acts)


def test_correction_keeps_the_original_and_recalculates(c):
    login(c)
    upload(c, "U-2", "/bad.pdf", "/summary.pdf")
    r = c.post("/api/claims/U-2/correct", json={"field": "diagnosis", "value": "Cataract", "reason": "Misread stamp"})
    assert r.status_code == 200
    d = c.get("/api/claims/U-2").json()
    f = d["extraction"]["fields"]["diagnosis"]
    assert (f["value"], f["extracted_value"], f["origin"], d["claim_type"]) == ("Cataract", "Acute appendicitis", "officer", "cataract")
    assert c.post("/api/claims/U-2/correct", json={"field": "admission_date", "value": "soon", "reason": "xxxxx"}).status_code == 422


def test_fraud_review_search_bulk_and_export(c):
    login(c)
    f = c.get("/api/fraud").json()["items"][0]
    assert c.post(f"/api/fraud/{f['id']}/verify", json={"verification": "confirmed", "note": "Checked with hospital"}).status_code == 200
    assert c.get("/api/claims", params={"q": "asha", "sort": "-total_billed"}).json()["total"] >= 2
    assert c.get("/api/claims", params={"q": "%"}).json()["total"] == 0  # wildcards are data, not patterns
    assert c.get("/api/claims", params={"sort": "password"}).status_code == 422
    assert c.post("/api/claims/bulk", json={"ids": ["U-1", "U-2"], "action": "reprocess"}).json()["skipped"] == ["U-1"]
    assert c.get("/api/claims/export.csv").text.startswith("id,policy_number")


def test_assistant_answers_only_from_records(c):
    login(c)
    wait(lambda: c.get("/api/claims/U-1").json(), lambda j: j["status"] == "ready")
    ask = lambda q: c.post("/api/claims/U-1/assistant", json={"question": q}).json()  # noqa: E731
    a = ask("How was the payable amount calculated?")
    assert "₹16,400" in a["answer"] and any(s["kind"] == "document" for s in a["sources"]) and any(s["kind"] == "policy" for s in a["sources"])
    assert "cannot answer" in ask("Tell me a joke about zebras")["answer"]
    assert "ID card" in ask("Which documents are missing?")["answer"]


def test_supervisor_only_settings_and_audit_tampering_is_detected(c):
    login(c)
    assert c.put("/api/settings", json={"host_cost_per_hour_inr": 5}).status_code == 403
    login(c, "boss")
    assert c.put("/api/settings", json={"host_cost_per_hour_inr": 5}).status_code == 200
    assert c.get("/api/audit/verify").json()["intact"]
    from sqlalchemy import text
    from app.core.db import engine
    with engine.begin() as e:
        e.execute(text("UPDATE audit_events SET reason='edited' WHERE action='override'"))
    assert c.get("/api/audit/verify").json()["intact"] is False


def test_officer_sets_the_network_once_per_hospital(c):
    login(c)
    for i in ("H-1", "H-2"):
        upload(c, i, "/new_bill.pdf", "/new_summary.pdf")
    get = lambda i: c.get(f"/api/claims/{i}").json()  # noqa: E731
    assert get("H-1")["adjudication"]["network"] == {"in_network": None, "used": True} and get("H-1")["claim_type"] == "daycare"
    pay = {"action": "approve", "reason": "Checked with the hospital"}
    assert "network" in c.post("/api/claims/H-1/decision", json=pay).json()["detail"]  # not payable while unknown
    assert set(c.post("/api/claims/H-1/network", json={"in_network": False}).json()["recalculated"]) == {"H-1", "H-2"}
    assert [get(i)["payable_amount"] for i in ("H-1", "H-2")] == [14365, 14365]
    upload(c, "H-3", "/new_bill.pdf", "/new_summary.pdf")  # a later claim takes the answer from the hospital
    assert get("H-3")["payable_amount"] == 14365 and any(i["clause"] == "1.2" and i["applies"] for i in get("H-3")["interpretations"])
    assert c.post("/api/claims/H-1/decision", json={"action": "partial", "amount": 14365, "reason": "Outside the network"}).status_code == 200
    assert c.post("/api/claims/H-2/network", json={"in_network": True}).json()["recalculated"].count("H-1") == 0  # decided claims stay
    assert (get("H-1")["payable_amount"], get("H-2")["payable_amount"]) == (14365, 16900)
    assert c.post("/api/claims/H-1/network", json={"in_network": True}).status_code == 409
    upload(c, "H-4", "/bill.pdf", "/summary.pdf")
    assert c.post("/api/claims/H-4/network", json={"in_network": False}).status_code == 409  # admitted in 2026
    e = next(h for h in get("H-2")["history"] if h["action"] == "network_set")
    assert (e["actor"], e["old"], e["new"]["in_network"], e["origin"]) == ("tester", {"in_network": False}, True, "officer")
    assert c.get("/api/settings").json()["hospitals"][0]["in_network"] is True


def test_demo_login_cannot_set_the_network(c):
    c.cookies.clear()
    c.post("/api/auth/login", json=c.get("/api/auth/demo").json())
    assert c.post("/api/claims/H-2/network", json={"in_network": False}).status_code == 403


def test_release_recalculates_only_open_claims_with_the_wrong_rule_set(c):
    """What happens to the queue when the new rules go live."""
    from app.core.db import session_scope
    from app.models import Claim
    login(c)
    upload(c, "R-1", "/new_bill.pdf", "/new_summary.pdf")
    with session_scope() as s:
        for i in ("R-1", "H-1"):  # as if both had been calculated before the change was shipped
            r = s.get(Claim, i)
            r.adjudication, r.payable_amount = {**r.adjudication, "rules_version": "2026.12-base"}, 1
    assert pipeline.recalculate_outdated() == ["R-1"]  # H-1 is decided; every 2026 claim keeps its result
    assert c.get("/api/claims/R-1").json()["payable_amount"] == 16900 and c.get("/api/claims/H-1").json()["payable_amount"] == 1
    assert pipeline.recalculate_outdated() == []


def test_saved_change_request_evaluation_is_shown(c):
    login(c)
    d = c.get("/api/evaluation/change-request").json()
    assert len(d["cases"]) == 9 and all((x["after"]["payable"], x["after"]["decision"], x["after"]["claim_type"]) == (x["payable"], x["decision"], x["claim_type"]) for x in d["cases"])


def test_llm_guard():
    from app.services.llm import grounded
    assert grounded("Pay ₹16,400 [1]", "Payable ₹16,400.00 [1]") and not grounded("Pay ₹17,000", "Payable ₹16,400")


def test_timestamps_read_back_as_utc_whatever_the_database_session_uses():
    from datetime import datetime, timedelta, timezone
    from app.models import UTCDateTime
    ist = datetime(2026, 12, 23, 23, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert UTCDateTime().process_result_value(ist, None).isoformat() == "2026-12-23T17:30:00+00:00"
    assert UTCDateTime().process_result_value(datetime(2026, 12, 23, 17, 30), None).isoformat() == "2026-12-23T17:30:00+00:00"


def test_only_the_contract_health_and_login_are_open_to_the_public():
    """The site is on the internet: any new route must ask for a login unless it is listed here."""
    import re
    from fastapi.testclient import TestClient
    from app.main import app
    public = {"/api/health", "/api/eval/claims", "/api/eval/claims/status/{claim_id}", "/api/auth/login", "/api/auth/logout", "/api/auth/demo"}
    anon, open_routes = TestClient(app), set()
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            r = anon.request(method, re.sub(r"\{[^}]+\}", "1", path), json={} if method in ("post", "put") else None)
            if r.status_code != 401:
                open_routes.add(path)
    assert open_routes <= public


def test_public_demo_login_can_look_and_change_nothing():
    import re
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as v:
        d = v.get("/api/auth/demo").json()
        assert v.post("/api/auth/login", json=d).json()["role"] == "viewer"
        allowed = set()
        for path, ops in app.openapi()["paths"].items():
            if path.startswith(("/api/auth", "/api/eval/")):
                continue
            for method in ops:
                r = v.request(method, re.sub(r"\{[^}]+\}", "1", path), json={} if method in ("post", "put") else None)
                if method != "get" and r.status_code != 403:
                    allowed.add(path)
        assert allowed == {"/api/claims/{cid}/assistant"}
        assert v.get("/api/claims").status_code == 200 and v.get("/api/dashboard").status_code == 200
        assert v.get("/api/claims/export.csv").status_code == 403 and v.get("/api/documents/1/original").status_code == 403


def test_demo_page_never_shows_an_account_that_can_act(monkeypatch):
    from fastapi.testclient import TestClient
    from app.core.config import get_settings
    from app.main import app
    with TestClient(app) as v:
        monkeypatch.setattr(get_settings(), "demo_login", "tester:test-password-1")
        assert v.get("/api/auth/demo").json() == {"username": None, "password": None}
