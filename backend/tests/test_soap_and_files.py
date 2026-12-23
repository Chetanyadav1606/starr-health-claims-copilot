import pytest
import requests

from app.core.config import get_settings
from app.services.ingestion import files
from app.services.ingestion.files import FileRejected, download, safe_name, sniff, validate
from app.services.soap.client import NS, SoapClient, SoapError, build_envelope, parse_response, redact

ENV = '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" xmlns:c="%s"><s:Body>%s</s:Body></s:Envelope>'
fault = lambda code: (500, ENV % (NS, f"<s:Fault><faultstring>x</faultstring><detail><c:ErrorCode>{code}</c:ErrorCode></detail></s:Fault>"))  # noqa: E731
ok = lambda **k: (200, ENV % (NS, "<c:R>" + "".join(f"<c:{a}>{b}</c:{a}>" for a, b in k.items()) + "</c:R>"))  # noqa: E731
LOGIN = ok(SessionToken="tok", ExpiresInSeconds=300)


class Core:
    """Scripted stand-in for the SOAP service."""
    def __init__(self, *script):
        self.script, self.calls = list(script), []

    def post(self, url, data, timeout, headers):
        op = headers["SOAPAction"].strip('"').rsplit("/", 1)[-1]
        self.calls.append((op, data.decode()))
        r = LOGIN if op == "Login" else self.script.pop(0)
        if isinstance(r, Exception):
            raise r
        return type("R", (), {"status_code": r[0], "text": r[1]})()


def client(*script):
    traces, naps = [], []
    c = SoapClient("http://x", "user", "secret", traces.append, naps.append)
    c._http = Core(*script)
    return c, c._http, traces, naps


def ops(core):
    return [o for o, _ in core.calls]


def test_busy_is_retried_with_growing_backoff():
    c, core, _, naps = client(fault("SYSTEM_BUSY"), fault("SYSTEM_BUSY"), ok(Status="DECIDED"))
    assert c.get_claim_status("X")["Status"] == "DECIDED" and len(naps) == 2 and naps[1] > naps[0]


def test_expired_session_logs_in_again():
    c, core, _, _ = client(fault("SESSION_EXPIRED"), ok(Status="DECIDED"))
    c.get_claim_status("X")
    assert ops(core) == ["Login", "GetClaimStatus", "Login", "GetClaimStatus"]


def test_session_is_renewed_before_the_26th_call():
    c, core, _, _ = client(*[ok(Status="A")] * 26)
    for _ in range(26):
        c.get_claim_status("X")
    assert ops(core).count("Login") == 2 and ops(core)[26] == "Login"


def test_business_fault_is_not_retried():
    c, core, _, _ = client(fault("POLICY_NOT_FOUND"))
    with pytest.raises(SoapError, match="POLICY_NOT_FOUND"):
        c.get_policy("X")
    assert ops(core) == ["Login", "GetPolicy"]


def test_retry_after_a_lost_reply_reuses_the_request_id():
    c, core, _, _ = client(requests.ConnectionError(), ok(ReferenceNumber="REF", Status="ACCEPTED"))
    assert c.submit_decision("C1", "approve", 100, "ok", "RID-1")["ReferenceNumber"] == "REF"
    assert sum("<v1:RequestId>RID-1<" in d for o, d in core.calls if o == "SubmitClaimDecision") == 2
    with pytest.raises(ValueError):
        c.submit_decision("C1", "approve", 100, "ok", "")


def test_gives_up_after_the_limit():
    c, core, _, _ = client(*[fault("SYSTEM_BUSY")] * 10)
    with pytest.raises(SoapError, match="SYSTEM_BUSY"):
        c.get_claim_status("X")
    assert ops(core).count("GetClaimStatus") == get_settings().soap_max_attempts


def test_logs_never_hold_credentials_or_tokens():
    c, _, traces, _ = client(ok(Status="A"))
    c.get_claim_status("X")
    blob = "".join(t.request + (t.response or "") for t in traces)
    assert "secret" not in blob and "tok<" not in blob and "***" in redact("<a:Password>zz</a:Password>")


def test_xml_is_escaped_and_entity_attacks_are_refused():
    assert "&lt;b&gt; &amp;" in build_envelope("Op", {"A": "<b> &"})
    with pytest.raises(SoapError, match="BAD_RESPONSE"):
        parse_response('<!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>')


# ---- files ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://127.0.0.1/a.pdf", "http://localhost/a.pdf", "http://169.254.169.254/latest/meta-data", "http://10.0.0.5/a", "http://[::1]/a",
                                 "http://[::ffff:127.0.0.1]/a", "http://0.0.0.0/a", "ftp://example.com/a", "file:///etc/passwd", "http://u:p@example.com/a", "http://example.com:8080/a"])
def test_ssrf_targets_are_refused(url, monkeypatch):
    monkeypatch.setattr(get_settings(), "eval_allow_private_hosts", False)
    with pytest.raises(FileRejected):
        download(url)


def test_redirect_to_internal_host_is_refused(monkeypatch):
    monkeypatch.setattr(get_settings(), "eval_allow_private_hosts", False)
    seen = []
    def resolve(host, port):
        seen.append(host)
        if host == "metadata.test":
            raise FileRejected("URL points to a non-public address")
        return "203.0.113.1"
    class Pool:
        def __init__(self, *a, **k): pass
        def request(self, *a, **k): return type("R", (), {"status": 302, "headers": {"Location": "http://metadata.test/x"}, "release_conn": lambda s: None})()
        def close(self): pass
    monkeypatch.setattr(files, "_public_ip", resolve)
    monkeypatch.setattr(files.urllib3, "HTTPSConnectionPool", Pool)
    with pytest.raises(FileRejected, match="non-public"):
        download("https://good.test/a.pdf")
    assert seen == ["good.test", "metadata.test"]


def test_type_is_decided_by_content():
    with pytest.raises(FileRejected):
        sniff(b"<html>")
    with pytest.raises(FileRejected, match="damaged"):
        validate(b"%PDF-1.7 broken")
    with pytest.raises(FileRejected, match="empty"):
        validate(b"")


def test_names_cannot_escape():
    assert safe_name("../../etc/passwd") == "passwd" and safe_name("..\\..\\x.pdf") == "x.pdf" and safe_name("...") == "document"
