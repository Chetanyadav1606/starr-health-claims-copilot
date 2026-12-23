# Evaluation report: Version 1.1, 60 claims

Run 3, 2026-12-23 18:59 UTC. 20 of 20 gold claims processed.

| Metric | Value |
|---|---|
| Decision accuracy | 100.0% |
| Payable amount MAE | ₹0.0 |
| Payable exact | 20/20 |
| Clause sets exact | 100.0% |
| Field precision / recall / F1 | 0.990 / 0.990 / 0.990 |
| Latency mean / p50 / p95 | 14.48 / 12.68 / 36.56 s |
| Estimated cost per claim | ₹0.0322 |

Host cost of ₹8.0/hour (setting) x mean processing time of one claim. No paid model API is called.

| Field | Precision | Recall | F1 |
|---|---|---|---|
| patient_name | 1.000 | 1.000 | 1.000 |
| admission_date | 1.000 | 1.000 | 1.000 |
| discharge_date | 0.950 | 0.950 | 0.950 |
| diagnosis | 1.000 | 1.000 | 1.000 |
| total_billed | 1.000 | 1.000 | 1.000 |

| Stage | Mean seconds |
|---|---|
| ocr | 13.297 |
| policy_lookup | 4.628 |
| extraction | 0.0 |
| fraud | 0.0 |
| adjudication | 0.001 |

## Language model as second reader of clauses

180 clause readings on all processed claims. Quote found word for word in the policy: 175. Same yes or no as the rules engine: 153 of 153. It never changes an amount.

## Mismatches

- CLM016 discharge_date: expected 2026-10-17, got 2026-10-14

## Limitations

- The gold set has 20 claims, so one wrong claim moves decision accuracy by 5 points.
- Gold covers approve, partial and query. It has no rejected claim, no duplicate bill and no identity mismatch; those paths are covered by unit tests, not by this score.
- For CLM016 gold gives a discharge date (2026-10-17) that is printed on no document; both documents say 2026-10-14. We report what is printed, so this field is scored as wrong.
- The 5% limit for incidental non-payables (approve or partial) was inferred from gold: approvals are at most 1.5%, partials start at 9.1%.
- Parser vocabulary and thresholds were developed while looking at these same documents, so expect lower scores on unseen hospital layouts.
