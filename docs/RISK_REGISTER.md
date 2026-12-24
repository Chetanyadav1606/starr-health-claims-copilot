# Risk register

L = likelihood, I = impact (1 low, 3 high).

| # | Risk | L | I | What reduces it now | What remains |
|---|---|---|---|---|---|
| 1 | Hospital layouts not seen in the dataset are misread | 3 | 3 | Confidence per field, missing fields shown, totals cross-checked, officer decides | Accuracy on unseen layouts is unknown. Measure in the shadow week |
| 2 | Bill scanned twice is counted twice | 2 | 3 | Repeat scans matched on number digits or all charges; happened in development and has a regression test | Two scans that are both badly misread |
| 3 | Approve/partial limit (5%) differs from Starr's real rule | 2 | 2 | One value in `rules.json`; amount payable is not affected | Confirm with Starr |
| 4 | Core outage or slowness | 3 | 2 | Retry, backoff, stored member record with review mark | Decisions are delayed |
| 5 | Same decision submitted twice | 1 | 3 | RequestId fixed before the first attempt | None known |
| 6 | Public evaluation endpoint abused | 2 | 2 | Address checks, size and queue limits, separate claim space, off switch | No per-client rate limit; add one at the proxy |
| 7 | Patient data leaves India | 1 | 3 | In-process OCR and own language model, no external AI | The demo server is in Indonesia (synthetic data only). No real claim may be loaded there. A pilot needs an India region; backup and core locations need confirmation |
| 8 | Officers trust the recommendation blindly | 2 | 3 | Reasons, sources and doubts shown; override rate tracked | Needs supervisor sampling |
| 9 | Clever tampering that keeps totals consistent | 2 | 3 | Duplicate and identity checks | No image-forensics check exists |
| 11 | Language model gives a wrong reading | 3 | 1 | It cannot change amounts; quote must match the policy; compared with the rules | Officers may spend time on a false disagreement |
| 12 | Demo server runs out of student credit or stops | 2 | 3 | Everything restarts by itself after a reboot; nightly database copy | Azure stops the server when the credit is used up; about 66 US dollars from 24 December to 21 January |
| 10 | Change request breaks existing results | 2 | 3 | Rule sets by admission date; full tests and gold comparison run after each change | M7 changed none of the 60 claims |
