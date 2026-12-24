# Starr Intelligence

### [Open the live site](https://starr-chetan.indonesiacentral.cloudapp.azure.com) · [Watch the 2-minute tour](docs/media/demo.mp4)

Demo login, for everyone: username **`demo`**, password **`starr-demo-2026`**. It opens every screen and cannot change anything.

[![A quick look at the app. Select it for the full video](docs/media/preview.webp)](docs/media/demo.mp4)

AI-powered claims operations. Reads scanned health insurance claims, applies the policy wording, calculates what is payable, flags suspicious bills, and hands an officer a recommendation in which every number can be traced to a page and a clause.

```mermaid
flowchart LR
  A[Documents] --> B[OCR] --> C[Fields with source] --> D[Fraud checks] --> E[Rules engine]
  P[Policy wordings] --> E
  K[(Core system)] -- member record --> C
  E --> O[Officer decides] --> K
  E & O --> L[(Audit chain)]
```

- **Money is calculated by rules, never by a model.** `Decimal`, rounded per line, each step cites its clause.
- **Every field points at its source.** Click a value and the page opens with the text highlighted.
- **A language model gives a second opinion on policy clauses**, with a quote that must match the policy word for word. It cannot change an amount.
- **Documents stay on the server.** OCR and the language model run on our own server. No external AI service is used.

> **Live demo: https://starr-chetan.indonesiacentral.cloudapp.azure.com** (sign in with the demo login above). It holds synthetic competition data only and runs in Azure's **Indonesia Central** region, because the student account used for it offers no region in India. **Real claims need a server in an India region.**

## Screenshots

The people, hospitals and bills in the pictures and the video are made up. They were recorded on a test copy with a stand-in core system: [scripts/demo_site.py](scripts/demo_site.py).

| | |
|---|---|
| ![Claim page: documents, extracted values and the calculation side by side](docs/media/workspace.png) **Claim page.** Select a value to see where it was read | ![Dashboard with a line showing where every claim is](docs/media/dashboard.png) **Dashboard.** Where every claim is |
| ![Fraud page with four alerts and the claims that share a bill](docs/media/fraud.png) **Fraud.** Four checks, each with evidence | ![Assistant answering how the amount was calculated, with sources](docs/media/assistant.png) **Assistant.** Answers from one claim, with sources |
| ![Landing page](docs/media/landing.png) **Landing page** | ![Sign-in page with the demo login and copy buttons](docs/media/sign-in.png) **Sign in** |
| ![A day-care claim with the claim type, the network status and the co-pay calculation](docs/media/daycare.png) **Day-care claim, from January 2027.** The officer sets the hospital's network status | ![Old and new rules compared on nine new claims](docs/media/new-rules.png) **Evaluation centre.** Old and new rules on nine new claims |

## Results on the 20 gold claims

| Measure | Result |
|---|---|
| Decision and payable amount | 20 of 20 correct |
| Fields | 99 of 100 correct |
| All pages of a claim in one file instead of separate files | Same results on all 60 claims |
| Time per claim | median 12.7 s (4-core laptop, one worker) |

These rules were developed while looking at the same documents, so expect lower numbers on hospital layouts not seen before. Details and the one miss: [evals/REPORT.md](evals/REPORT.md).

## Change request M7, shipped 24 December 2026

From admission date **1 January 2027**, day-care claims have no room rent limit, and a hospital outside Starr's network adds a 15% co-pay, up to 30% in total. Claims admitted earlier keep the old rules.

| Set | Rules | Decisions | Payable exact | Mean error | Claim type |
|---|---|---|---|---|---|
| 9 new claims | Before (version 1.1) | 6/9 | 3/9 | ₹3,589 | 4/9 |
| 9 new claims | After (version 1.2) | 9/9 | 9/9 | ₹0 | 9/9 |
| 20 gold claims, all admitted in 2026 | Before (version 1.1) | 20/20 | 20/20 | ₹0 | 20/20 |
| 20 gold claims, all admitted in 2026 | After (version 1.2) | 20/20 | 20/20 | ₹0 | 20/20 |

The new claims are invented, with amounts worked out by hand: day-care, outside the network, both together, and one day before the cut-off. Each case is listed in [evals/CHANGE_REQUEST.md](evals/CHANGE_REQUEST.md).

**Why claims already in the queue were safe:** the rule set is picked by the claim's admission date, not by the day it is processed. All 60 claims gave the same result before and after. Decided claims are never calculated again.

## Run it locally

Needs Python 3.12, Node 24 and the competition dataset extracted into `dataset/` (not included here).

```bash
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt    # Linux and macOS: .venv/bin/pip
cp .env.example .env                                     # then fill in the values
cd frontend && npm ci && npm run build && cd ..
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Optional: install [Ollama](https://ollama.com), run `ollama pull qwen2.5:1.5b`, and the clause reader works too. Without it, set `STARR_LLM_BASE_URL=` to blank.

In a second terminal, load the 60 claims (about 13 minutes to process), then open http://localhost:8000:

```bash
.venv/Scripts/python scripts/import_dataset.py
```

For a server with HTTPS and PostgreSQL, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Evaluation API

No login, as the contract requires. Switch off with `STARR_EVAL_API_ENABLED=false`.

```bash
curl -X POST https://HOST/api/eval/claims -H "Content-Type: application/json" \
  -d '{"claim_id":"X1","policy_number":"STH0000000","files":["https://example.com/bill.pdf"],"network":true}'
# {"status_url":"/api/eval/claims/status/X1"}

curl https://HOST/api/eval/claims/status/X1
# {"status":"queued|processing|ready|failed","result":null or {...}}
```

`result` holds `decision` (approve, partial, reject, query), `payable_amount`, `fields`, `fraud_flags` and `claim_type` (inpatient, daycare). `network` says whether the hospital is in Starr's network; files are downloaded either way. Repeating a request returns the same result; changing its files or policy number processes it again.

The officer API is documented at `/api/docs` on a running server.

## Tests

| Command | Checks |
|---|---|
| `cd backend && pytest` | Rules, parser, fraud, SOAP client, API. Set `STARR_TEST_DATABASE_URL` to use PostgreSQL |
| `python scripts/reader_eval.py` | Language model on 16 diagnoses with known answers, 8 of them not in the dataset |
| `python scripts/change_request_eval.py` | Change request M7: 9 new claims and the gold set, before and after |
| `cd frontend && node m7-check.mjs URL` | Day-care and network status in a browser, on the demo site |
| `python scripts/run_evaluation.py` | Gold comparison of processed claims |
| `python scripts/contract_check.py URL --files FILES_URL --claims CLM001` | Evaluation contract on a running server |
| `cd frontend && node ui-check.mjs` | Every screen, dark, light and phone |
| `cd frontend && node flow-check.mjs URL FOLDER POLICY` | Officer journey. Sends one real decision to the configured core |

## Known limits

- Starr has given no list of network hospitals. For uploaded claims an officer sets it once per hospital, and a claim admitted from 2027 cannot be paid until it is set.
- Hindi is not read. The dataset contains none, and no claim of support is made.
- The language model is small. Its yes or no answers are checked against the rules; its reasons can be wrong and are labelled as unchecked.
- Prescription handwriting is shown to officers but not used in decisions.
- The limit between "approve" and "partial" for small non-payable items (5%) is inferred from the gold set.
- Duplicate bills are found only among claims this server has already processed.
- The demo server is in Indonesia, so it does not meet the India residency requirement for real claims.
- The evaluation endpoint has size and queue limits but no per-client rate limit.

## Documents

[Architecture](docs/ARCHITECTURE.md) · [Dataset](docs/DATASET_ANALYSIS.md) · [Policies](docs/POLICY_ANALYSIS.md) · [SOAP](docs/SOAP_API.md) · [Pilot plan](docs/ROLLOUT_PLAN.md) · [Risks](docs/RISK_REGISTER.md) · [Deployment](docs/DEPLOYMENT.md) · [Public access without a server](docs/PUBLIC_ACCESS.md) · [Status](PROJECT_STATUS.md)
