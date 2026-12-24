# Project status

Updated 24 December 2026. Deadline 27 December 2026, 11:59 PM IST.

## Needed from the project owner

| What | Why |
|---|---|
| Official M7 text | The claim type and co-pay rule must not be guessed |
| Hosting: Hugging Face PRO ($9 a month), or another host | Hugging Face does not run Docker apps on its free plan |

## Compliance checklist

| Part | Category | Evidence |
|---|---|---|
| M1 Discovery and rollout plan | Complete | `docs/ROLLOUT_PLAN.md`, `RISK_REGISTER.md`, `ARCHITECTURE.md` |
| M2 Ingestion and extraction | Complete and tested | 60 of 60 claims processed, 286 files; 99 of 100 gold fields; same results when all pages are in one file |
| M3 Adjudication | Complete and tested | 20 of 20 gold decisions, amounts and clause sets |
| M3 Clause reading by language model with citations | Complete and tested | Real local model on the processed claims; see `evals/REPORT.md` |
| M4 Four fraud checks | Complete and tested | All four occur in the dataset and are flagged; unit tests |
| M5 Officer workbench | Complete and tested | 15 screens in dark, light and phone; officer journey in a real browser |
| M6 SOAP integration | Complete and tested | Real sandbox: login, lookup, submission, repeat with same RequestId, reconciliation |
| M7 Change request | Blocked by external dependency | Rules format ready and tested with a made-up rule |
| Evaluation API | Complete and tested locally | `contract_check.py` on 4 claims over HTTP. Not tested live |
| Evaluation Centre | Complete and tested | `evals/REPORT.md` |
| Audit trail | Complete and tested | Chain check passes on SQLite and PostgreSQL |
| PostgreSQL | Complete and tested | All tests pass on PostgreSQL 18 |
| Docker | Complete and tested locally | Image built; app and PostgreSQL containers gave the gold result for CLM008. The language model container and the HTTPS proxy (Caddy) are untested; the proxy needs a real domain and is untested |
| Public deployment | Blocked by external dependency | Hugging Face package is ready (`deploy/huggingface/`, `scripts/deploy_hf.py`). Restore and backup were rehearsed locally with the real data and hard stops. Not live: the plan must be chosen first. The container itself has not been built |
| GitHub repository | Complete | Public, no dataset or secrets |
| Bonus: claim assistant | Complete and tested | Answers from records with sources. Rewording by a language model is not tested |
| Bonus: Hindi handwriting | Incomplete | Not built; no Hindi in the dataset to test with |

## Known misses

- CLM016 discharge date differs from gold. Gold's date is on none of its documents.
- 5% limit between approve and partial is inferred.

## Next

1. Build M7 when the text arrives, then rerun all tests and the gold comparison.
2. Choose the hosting plan, deploy, run the contract and screen checks on the public address, restart once and check the data.
3. Rehearse `docs/WALKTHROUGH.md`.
