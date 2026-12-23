# Architecture

```mermaid
flowchart LR
  subgraph IN[Intake]
    U[Officer upload] --> V[Validate and store original]
    E[POST /api/eval/claims] --> D[Guarded download] --> V
  end
  V --> Q[(Job queue in the database)]
  subgraph W[Worker]
    Q --> O[OCR, in-process] --> P[Classify and parse] --> M[Merge documents]
    C1[Core GetPolicy] --> M
    M --> F[4 fraud checks] --> R[Rules engine]
  end
  PW[Policy wordings] --> R
  R --> WB[Officer workbench]
  WB --> DEC[Decision] --> S[SOAP submit with RequestId] --> CORE[(Starr core)]
  R & WB & S --> A[(Hash-chained audit trail)]
```

One FastAPI process serves the API and the built React app, and runs the workers as threads. State lives in PostgreSQL (SQLite for local work) and a content-addressed file folder.

| Stage | Code | Output |
|---|---|---|
| Intake | `services/ingestion/files.py` | type from bytes, SHA-256, original kept unchanged |
| OCR | `services/extraction/ocr.py` | lines with text, confidence, box, skew |
| Parse | `services/extraction/parse.py` | document type, fields, line items with source |
| Merge | `services/extraction/merge.py` | one value per field, conflicts, repeat scans removed |
| Fraud | `services/fraud/checks.py` | flags with evidence |
| Policy | `services/policy/catalog.py` | clauses, coordinates, limits |
| Adjudication | `services/adjudication/engine.py` | line and claim calculation, decision |
| Core | `services/soap/client.py`, `services/decisions.py` | member record, submission, reconciliation |

## Decisions and why

**Rules decide money, a model never does.** The engine is a pure function using `Decimal`. Same input, same rupees, and every step names its clause.

**Extraction is OCR plus a layout parser, not an LLM.** On these documents it reads all fields at no token cost, and every value has coordinates. The cost: new hospital layouts may need new labels, and free-form letters are out of reach.

**The language model is optional and boxed in.** Pointed at a model we host (Ollama or vLLM), it suggests how to read a bill item the policy does not name and rephrases assistant answers. Text containing a number that is not in its sources is thrown away. Without a model, both features fall back to rules.

**The queue is a database table, not Redis and Celery.** One less service to run, and a job cannot be lost between two systems. At 40,000 claims a month the average is under one claim a minute. `workers/queue.py` is the only file to replace if that stops being enough.

**Evaluation claims are kept apart.** The contract requires an endpoint without login, so its claims are stored as `EVAL-…` and can never overwrite real ones.

## Scale

Measured: about 13 s per claim on a 4-core laptop, one claim at a time, which is roughly 6,600 a day against a need of about 1,300 (40,000 / 30). OCR is nearly all of it and is CPU-bound, so capacity grows with cores: more workers per host, or more containers on the same PostgreSQL. The one shared limit is the core: one call per claim at 2–6 s. Peak-hour behaviour on the real host has not been load-tested.

## Security

- Downloads: http(s) on ports 80/443, public addresses only, address resolved once and pinned, redirects re-checked, size limit.
- Files are identified by content; names are sanitised and never used as paths.
- XML is parsed with entity expansion refused. Passwords use scrypt. Sessions are signed, HttpOnly, SameSite=Strict cookies.
- Logs contain no patient data. SOAP traces mask credentials and tokens but do contain member data, so they sit behind login.
