"""Adapter for the Starr Health Core v1 SOAP service (see docs/SOAP_API.md for observed behaviour).

* Sessions last 300 s or 25 calls. We renew slightly early and also react to SESSION_EXPIRED faults.
* SYSTEM_BUSY and transport failures are retried with exponential backoff and jitter.
* SubmitClaimDecision always carries a RequestId, so a retry can never create a second submission.
"""
import random
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from xml.sax.saxutils import escape

import requests
from defusedxml import ElementTree

from ...core.config import get_settings

NS = "http://starrhealth.example/core/v1"
MAX_CALLS, RENEW_BEFORE = 25, 20
RETRYABLE = {"SYSTEM_BUSY", "TRANSPORT_ERROR", "BAD_RESPONSE"}


class SoapError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


@dataclass
class SoapTrace:
    operation: str
    claim_id: str | None
    attempt: int
    outcome: str
    http_status: int | None
    latency_ms: int
    request: str
    response: str | None


def redact(xml: str) -> str:
    return re.sub(r"(<(?:\w+:)?(Password|SessionToken|Username)>)[^<]*(</)", r"\1***\3", xml)


def build_envelope(op: str, params: dict) -> str:
    body = "".join(f"<v1:{k}>{escape(str(v))}</v1:{k}>" for k, v in params.items() if v is not None)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:v1="{NS}">'
        f"<soapenv:Body><v1:{op}>{body}</v1:{op}></soapenv:Body></soapenv:Envelope>"
    )


def parse_response(xml: str) -> dict:
    """Flatten the response body into {LocalName: text}. Raises SoapError for faults."""
    try:
        root = ElementTree.fromstring(xml.encode())
    except Exception as e:
        raise SoapError("BAD_RESPONSE", f"response is not XML ({e})")
    leaves = {el.tag.split("}")[-1]: (el.text or "").strip() for el in root.iter() if len(el) == 0}
    if any(el.tag.split("}")[-1] == "Fault" for el in root.iter()):
        raise SoapError(leaves.get("ErrorCode", "SOAP_FAULT"), leaves.get("faultstring", "unknown fault"))
    return leaves


class SoapClient:
    def __init__(self, url=None, username=None, password=None, on_trace: Callable[[SoapTrace], None] | None = None,
                 sleep=time.sleep):
        s = get_settings()
        self.url, self.username, self.password = url or s.soap_url, username or s.soap_username, password or s.soap_password
        self.timeout, self.max_attempts = s.soap_timeout, s.soap_max_attempts
        self.on_trace, self.sleep = on_trace, sleep
        self._lock = threading.RLock()
        self._http = requests.Session()
        self._token: str | None = None
        self._expires = 0.0
        self._calls = 0

    @property
    def configured(self) -> bool:
        return bool(self.url and self.username and self.password)

    def session_info(self) -> dict:
        active = bool(self._token) and time.monotonic() < self._expires
        return {"configured": self.configured, "active": active, "calls_used": self._calls, "call_limit": MAX_CALLS,
                "seconds_left": max(0, int(self._expires - time.monotonic())) if active else 0}

    # -- transport -------------------------------------------------------------------------------
    def _post(self, op: str, params: dict, claim_id: str | None, attempt: int) -> dict:
        xml = build_envelope(op, params)
        t, status, text, outcome = time.monotonic(), None, None, "ok"
        try:
            r = self._http.post(self.url, data=xml.encode(), timeout=self.timeout, headers={
                "Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{NS}/{op}"'})
            status, text = r.status_code, r.text
            return parse_response(text)
        except requests.RequestException as e:
            outcome = "TRANSPORT_ERROR"
            raise SoapError(outcome, type(e).__name__)
        except SoapError as e:
            outcome = e.code
            raise
        finally:
            if self.on_trace:
                self.on_trace(SoapTrace(op, claim_id, attempt, outcome, status,
                                        int((time.monotonic() - t) * 1000), redact(xml), redact(text) if text else None))

    def _backoff(self, attempt: int):
        self.sleep(min(8.0, 0.5 * 2 ** (attempt - 1)) + random.uniform(0, 0.3))

    def _login(self):
        for attempt in range(1, self.max_attempts + 1):
            try:
                out = self._post("Login", {"Username": self.username, "Password": self.password}, None, attempt)
                self._token = out["SessionToken"]
                self._expires = time.monotonic() + int(out.get("ExpiresInSeconds", 300)) - RENEW_BEFORE
                self._calls = 0
                return
            except SoapError as e:
                if e.code not in RETRYABLE or attempt == self.max_attempts:
                    raise
                self._backoff(attempt)

    def call(self, op: str, params: dict, claim_id: str | None = None) -> dict:
        if not self.configured:
            raise SoapError("NOT_CONFIGURED", "SOAP credentials are not set (STARR_SOAP_USERNAME / STARR_SOAP_PASSWORD)")
        with self._lock:  # the core allows one budget of 25 calls per session, so calls are serialised
            for attempt in range(1, self.max_attempts + 1):
                if not self._token or self._calls >= MAX_CALLS or time.monotonic() >= self._expires:
                    self._login()
                self._calls += 1
                try:
                    return self._post(op, {"SessionToken": self._token, **params}, claim_id, attempt)
                except SoapError as e:
                    if e.code == "SESSION_EXPIRED":
                        self._token = None
                        if attempt < self.max_attempts:
                            continue
                    if e.code not in RETRYABLE or attempt == self.max_attempts:
                        raise
                    self._backoff(attempt)
        raise SoapError("RETRIES_EXHAUSTED", op)

    # -- operations ------------------------------------------------------------------------------
    def get_policy(self, policy_number: str, claim_id: str | None = None) -> dict:
        r = self.call("GetPolicy", {"PolicyNumber": policy_number}, claim_id)
        return {
            "policy_number": r["PolicyNumber"], "plan": r["Plan"], "member_name": r["MemberName"],
            "age": int(r["Age"]), "gender": r.get("Gender"), "date_of_birth": r.get("DateOfBirth"),
            "sum_insured": int(float(r["SumInsured"])), "first_policy_start_date": r["FirstPolicyStartDate"],
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    def submit_decision(self, claim_id: str, decision: str, amount, remarks: str, request_id: str) -> dict:
        if not request_id:
            raise ValueError("RequestId is mandatory: without it the core creates duplicate submissions")
        return self.call("SubmitClaimDecision", {
            "ClaimId": claim_id, "Decision": decision.upper(), "PayableAmount": amount,
            "Remarks": remarks, "RequestId": request_id}, claim_id)

    def get_claim_status(self, claim_id: str) -> dict:
        return self.call("GetClaimStatus", {"ClaimId": claim_id}, claim_id)
