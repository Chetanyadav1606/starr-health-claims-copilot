# Changelog

## Unreleased

- Live demo on an Azure server in Indonesia with Docker Compose: HTTPS, firewall, nightly database backup.
- `scripts/live_check.py` checks a running server from outside. `contract_check.py --held` tests the contract without publishing any document.
- Made-up sample documents in `samples/`.
- Public landing page at `/` with one made-up claim. The workbench starts at `/dashboard`, sign-in is at `/login`.
- New look for sign-in, dashboard and claim workspace, with a line that shows where claims are. Rules, amounts, decisions and the evaluation API are unchanged.
- Public demo login on the sign-in page, with copy buttons. The server lets it read and ask the assistant, and refuses every change, export and original file.
- Screenshots and a 90-second video, made from invented claims with `scripts/demo_site.py` and `frontend/record-demo.mjs`.
- Guided tour after the first sign-in in a browser. It can be skipped and started again.
- Fixed: the language model wrongly disagreed on 6 fracture claims on the live server. The question for clause 3.1 is clearer, and the model server version is fixed. No amount was affected.
- Fixed: after a restart of the language model, waiting clause readings were left until the next app start. They are now tried again.
- `scripts/vm_release.sh` puts a version live and can return to the one before.
- Package for hosts with a temporary disk: restores claims, files and policies at start and saves changes every 15 seconds, in two checked copies.

## 1.1.0 (2026-12-24)

- Every page is classified, so one file may hold several documents, and a bill may run over several pages.
- Language model as second reader of clauses 3.1, 3.2 and 5.2, with a verified quote. It runs on our host and never changes an amount.
- Public access from a normal computer without a server or domain (`start-public.cmd`).
- Test that every route except the contract, health and login needs a login.
- Docker Compose installs the model. The evaluation report measures its agreement with the rules.

## 1.0.0 (2026-12-23)

- Evaluation contract, document pipeline, rules engine for three plans, four fraud checks.
- SOAP adapter with session renewal, retries, idempotent submission and reconciliation.
- Officer workbench, audit trail, evaluation centre.

Fixed while testing:

- Audit chain reported tampering on PostgreSQL when the database session was not in UTC.
- The assistant crashed the workspace in browsers where `scrollIntoView` returns a promise.
- A bill scanned twice could be counted twice when OCR read one character differently.

## Pending

- M7 change request (new claim type and co-pay rule): waiting for the official text. Extension point: `backend/app/services/adjudication/rules.json`.
