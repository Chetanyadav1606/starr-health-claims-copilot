# Pilot plan: five officers, four weeks

## Scope

One claims team of four officers and one supervisor, real incoming claims for the three supported plans. Officers decide every claim. The system recommends.

| Week | What happens | Gate to continue |
|---|---|---|
| 0 | Install in Mumbai region, load policies, 2-hour training on past claims | Gold set at or above 95% decision accuracy on the pilot server |
| 1 | Shadow: officers work as today, results are compared afterwards | No wrong amount without an alert or review mark |
| 2 | Officers use the workbench, supervisor checks every decision | Agreement at least 90% |
| 3–4 | Supervisor checks all overrides, all queries and a 10% sample | Success measures below |

## Success measures

| Measure | Target | Where to read it |
|---|---|---|
| Payable amount equals the supervisor's figure | ≥ 98% of claims | Overrides in Analytics |
| Recommendation followed | ≥ 90% | Analytics |
| Receipt to decision | 50% below the team's own baseline, measured in week 0 | Command centre |
| Processing failures | < 2% | System health |
| Decisions confirmed by the core within 5 minutes | ≥ 99% | Core integration |
| Fraud alerts dismissed as false | < 20% | Fraud |

## Where data lives

**The live demo does not meet this plan.** It runs in Azure Indonesia Central, because the student account used for it offers no India region, and it holds synthetic competition data only. The pilot below, with real claims, starts only on a server in an India region. The same Docker Compose file is used, so moving means a new server and no code change.

```mermaid
flowchart TB
  B[Officer browser] -- HTTPS --> C
  subgraph IN[India region host, ap-south-1 or equivalent]
    C[Caddy] --> A[App, OCR and rules]
    A --> P[(PostgreSQL)]
    A --> F[(Encrypted disk: originals)]
    A --> L[Self-hosted language model]
  end
  A -- SOAP --> K[(Starr core)]
```

OCR and rules run inside the app process and the language model on the same host, so there is no external AI provider to verify. To confirm before go-live: the host region, backup region, disk encryption, and where the SOAP endpoint itself terminates (the sandbox sits behind a CDN).

## Human approval

No claim is paid, rejected or queried without an officer. Departing from the recommendation needs a written reason. A decided claim can only be changed by a supervisor.

## Failure and rollback

| Event | Response |
|---|---|
| Server restarts | Queue and unsent decisions are in the database and resume; the RequestId prevents double submission |
| Core is down | Decisions wait as failed or pending and are retried from Core integration |
| Bad release | Run the previous image; migrations have downgrade steps; restore the nightly backup if data changed |
| Wrong recommendations | Officers go back to the current process the same hour. The core stays the system of record |

Stop the pilot if any wrong amount is paid because of the system without a warning, or if patient data leaves the approved region.

## Monitoring

`/api/health` for uptime; System health for queue, faults and stage times; weekly evaluation run and audit-chain check by the supervisor.
