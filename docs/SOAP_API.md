# SOAP core: verified behaviour

Observed on 23 December 2026 against the competition sandbox. Credentials are in the competition brief and in `.env`, not here.

- `POST /core`, SOAP 1.1, `SOAPAction: "<namespace>/<Operation>"`, namespace `http://starrhealth.example/core/v1`.
- No WSDL: `?wsdl` returns the plain-text help page. The adapter builds envelopes from the documented parameters.

| Operation | Parameters | Response |
|---|---|---|
| Login | Username, Password | SessionToken, ExpiresInSeconds (300) |
| GetPolicy | SessionToken, PolicyNumber | PolicyNumber, Plan (SMART, FAMILY, SENIOR), MemberName, Age, Gender, DateOfBirth, SumInsured, FirstPolicyStartDate |
| SubmitClaimDecision | SessionToken, ClaimId, Decision, PayableAmount, Remarks, RequestId | ReferenceNumber, Status |
| GetClaimStatus | SessionToken, ClaimId | Status, ReferenceNumber, PayableAmount |

Faults arrive as HTTP 500 with `detail/ErrorCode`: `SESSION_EXPIRED`, `POLICY_NOT_FOUND`, `INVALID_REQUEST`, `SYSTEM_BUSY`. An unknown token also returns `SESSION_EXPIRED`.

## Things worth knowing

- **Slow and flaky by design**: 2–6 s per call and random `SYSTEM_BUSY`. An unknown policy can return `SYSTEM_BUSY` first and `POLICY_NOT_FOUND` on retry.
- **The sandbox looks shared**: `GetClaimStatus` for CLM001 returned a decision we never sent. Reconciliation can therefore honestly show a mismatch if another team submits the same claim ID.
- **Sessions**: 5 minutes or 25 calls, whichever comes first.

## How the adapter responds (`services/soap/client.py`)

| Situation | Behaviour |
|---|---|
| Session near its end | New login 20 s early, or before the 26th call |
| `SESSION_EXPIRED` | New login, same request again |
| `SYSTEM_BUSY`, timeout, broken XML | Up to 6 attempts: 0.5, 1, 2, 4, 8 s plus jitter |
| `POLICY_NOT_FOUND`, `INVALID_REQUEST` | No retry; shown to the officer |
| Lost reply after a submission | Retried with the **same RequestId**, so the core returns the first result |
| Core unreachable during lookup | Last stored member record is used and the claim is marked for review |

A decision counts as submitted only when the core returned a reference number. Every call is stored with password and token masked.
