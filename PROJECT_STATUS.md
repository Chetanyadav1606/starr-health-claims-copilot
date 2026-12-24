# Project status

Updated 24 December 2026. Deadline 27 December 2026, 11:59 PM IST.

## Needed from the project owner

| What | Why |
|---|---|
| Starr's list of network hospitals, if there is one | Until then officers set the status once per hospital |
| Azure portal: a budget alert, and SSH limited to your own address | Both need your Azure login. If the student credit runs out, Azure stops the server |

## Compliance checklist

| Part | Category | Evidence |
|---|---|---|
| M1 Discovery and rollout plan | Complete | `docs/ROLLOUT_PLAN.md`, `RISK_REGISTER.md`, `ARCHITECTURE.md` |
| M2 Ingestion and extraction | Complete and tested | 60 of 60 claims processed, 286 files; 99 of 100 gold fields; same results when all pages are in one file |
| M3 Adjudication | Complete and tested | 20 of 20 gold decisions, amounts and clause sets |
| M3 Clause reading by language model with citations | Complete and tested | Real local model on the processed claims; see `evals/REPORT.md` |
| M4 Four fraud checks | Complete and tested | All four occur in the dataset and are flagged; unit tests |
| M5 Officer workbench | Complete and tested live | 15 screens in dark, light and phone; officer journey in a real browser |
| Landing page, guided tour, judge and demo accounts | Complete and tested live | `landing-check.mjs` in dark, light, phone and reduced motion. Return to the previous version tested: 8 seconds |
| M6 SOAP integration | Complete and tested | Real sandbox: login, lookup, submission, repeat with same RequestId, reconciliation |
| M7 Change request | Complete and tested | Shipped 24 December. `evals/CHANGE_REQUEST.md`: 9 of 9 new claims, gold unchanged; `m7-check.mjs` in a browser; cut-off tested on 31 December and 1 January; live contract checked with day-care and network true and false; going back and forward a version tested |
| Evaluation API | Complete and tested live | `contract_check.py --held` on 5 claims at the public address; download path tested with the made-up files in `samples/` |
| Evaluation Centre | Complete and tested | `evals/REPORT.md` |
| Audit trail | Complete and tested | Chain check passes on SQLite and PostgreSQL |
| PostgreSQL | Complete and tested | All 163 tests pass on PostgreSQL 17 |
| Docker | Complete and tested live | App, PostgreSQL, language model and Caddy containers run on the server |
| Public deployment | Complete and tested live | https://starr-chetan.indonesiacentral.cloudapp.azure.com, Azure Indonesia, synthetic data only. Gold evaluation, 45 screen checks and a full server restart passed: back in 34 seconds with all 60 claims. Mean 6.2 seconds per claim |
| GitHub repository | Complete | Public, no dataset or secrets |
| Bonus: claim assistant | Complete and tested | Answers from records with sources. Rewording by a language model is not tested |
| Bonus: Hindi handwriting | Incomplete | Not built; no Hindi in the dataset to test with |

## Known misses

- CLM016 discharge date differs from gold. Gold's date is on none of its documents.
- 5% limit between approve and partial is inferred.

## Next

1. Rehearse `docs/WALKTHROUGH.md`.
