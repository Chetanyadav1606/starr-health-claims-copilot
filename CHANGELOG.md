# Changelog

## 1.2.1 (2026-12-24)

- The Evaluation centre shows the change request M7 cases with the old and the new rules.
- New demo video and screenshots with a day-care claim and the network co-pay.
- Landing page explains rules by admission date.
- Fixed: names in the fraud diagram were cut off on phones, the last column of the claims queue was cut off on laptops, and some labels in Settings were unclear.

## 1.2.0 (2026-12-24): change request M7

**Why:** Starr Health approved two changes for its new policy year. They apply to claims admitted on or after 1 January 2027. Received and shipped on 24 December 2026.

**What changed**

- Rule sets by date. `rules.json` holds one set per effective date and the admission date of the claim picks it.
- New claim type, day-care: the discharge summary says "day care", or admission and discharge are on the same date. The room rent limit (4.1) and proportionate deduction (4.2) are not used. Non-payable items, waiting periods, the cataract sub-limit and co-pay still apply.
- New co-pay: 15% for a hospital outside Starr's network, after all other deductions, added to the age co-pay, at most 30% in total.
- Workbench: claim type in the queue, its filter, the claim page and the decision reason. Officers set the network status once per hospital. A claim admitted from 2027 cannot be approved for payment while it is unknown.
- Evaluation API: the result has `claim_type`. Nothing else in the answer changed.
- Settings show both rule sets and the hospital list.

**Fixed with it:** `"network": false` in the evaluation API was read as "do not download the files". It means a hospital outside the network, so files are now downloaded either way.

**Claims already in the queue:** the admission date decides, so no claim admitted in 2026 changed. At start the server calculates again only undecided claims whose stored result used the wrong rule set for their date. Decided claims are never touched. No database change was needed, so going back to the previous version stays possible.

**Evaluation:** 9 new claims, payable amount correct on 3 before and 9 after. Gold set 20 of 20 before and after. See `evals/CHANGE_REQUEST.md`.

## 1.1.1 (2026-12-24)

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
