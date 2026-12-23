# Changelog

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
