# Project status

Updated 23 December 2026. Deadline 27 December 2026, 11:59 PM IST.

## Needed from the project owner

| What | Why |
|---|---|
| Official M7 text | The claim type and co-pay rule must not be guessed |
| A server in an India region and a domain name | Public URL and live test |
| An empty GitHub repository `starr-health-claims-copilot` | Public code |

## Compliance checklist

| Part | Category | Evidence |
|---|---|---|
| M1 Discovery and rollout plan | Complete | `docs/ROLLOUT_PLAN.md`, `RISK_REGISTER.md`, `ARCHITECTURE.md` |
| M2 Ingestion and extraction | Complete and tested | 60 of 60 claims processed, 286 files; 99 of 100 gold fields |
| M3 Adjudication | Complete and tested | 20 of 20 gold decisions, amounts and clause sets |
| M3 Language model for unclear items | Implemented but not fully tested | Tested with fake replies only; off by default |
| M4 Four fraud checks | Complete and tested | All four occur in the dataset and are flagged; unit tests |
| M5 Officer workbench | Complete and tested | 15 screens in dark, light and phone; officer journey in a real browser |
| M6 SOAP integration | Complete and tested | Real sandbox: login, lookup, submission, repeat with same RequestId, reconciliation |
| M7 Change request | Blocked by external dependency | Rules format ready and tested with a made-up rule |
| Evaluation API | Complete and tested locally | `contract_check.py` on 4 claims over HTTP. Not tested live |
| Evaluation Centre | Complete and tested | `evals/REPORT.md` |
| Audit trail | Complete and tested | Chain check passes on SQLite and PostgreSQL |
| PostgreSQL | Complete and tested | All 103 tests pass on PostgreSQL 18 |
| Docker | Complete and tested locally | Image built; app and PostgreSQL containers gave the gold result for CLM008. The HTTPS proxy (Caddy) needs a real domain and is untested |
| Public deployment | Blocked by external dependency | Needs a server and a domain |
| GitHub repository | Blocked by external dependency | Needs an account |
| Bonus: claim assistant | Complete and tested | Answers from records with sources. Rewording by a language model is not tested |
| Bonus: Hindi handwriting | Incomplete | Not built; no Hindi in the dataset to test with |

## Known misses

- CLM016 discharge date differs from gold. Gold's date is on none of its documents.
- 5% limit between approve and partial is inferred.

## Next

1. Build M7 when the text arrives, then rerun all tests and the gold comparison.
2. Deploy, load the claims, run the contract check on the public URL.
3. Publish the code without dataset, `.env` or screenshots that show patient data.
4. Rehearse `docs/WALKTHROUGH.md`.
