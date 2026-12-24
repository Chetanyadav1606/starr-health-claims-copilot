# Change request M7: before and after

Written by `python scripts/change_request_eval.py --save`. The expected amounts were worked out by hand from the change request and the policy wording.

| Set | Rules | Decisions | Payable exact | Mean error | Claim type |
|---|---|---|---|---|---|
| 9 new claims | Before (version 1.1) | 6/9 | 3/9 | ₹3,589 | 4/9 |
| 9 new claims | After (version 1.2) | 9/9 | 9/9 | ₹0 | 9/9 |
| 20 gold claims, all admitted in 2026 | Before (version 1.1) | 20/20 | 20/20 | ₹0 | 20/20 |
| 20 gold claims, all admitted in 2026 | After (version 1.2) | 20/20 | 20/20 | ₹0 | 20/20 |

## The new claims

| Case | Covers | What | In network | Expected | Before | After | Working |
|---|---|---|---|---|---|---|---|
| M7-1 | day-care | Endoscopy. The summary says day-care, discharged the next morning, room above the limit. Family, admitted 2027-01-08 | yes | approve ₹28,000 | partial ₹20,000 | approve ₹28,000, daycare | No room limit for day-care: 28,000 in full |
| M7-2 | day-care | Dialysis. Same date, nothing written about day care. Smart, admitted 2027-02-11 | yes | approve ₹19,900 | partial ₹16,000 | approve ₹19,900, daycare | No room limit for day-care: 19,900 in full |
| M7-3 | both | Cataract day-care outside the network. Senior, admitted 2027-01-15 | no | partial ₹21,000 | partial ₹24,000 | partial ₹21,000, daycare | Cataract limit 30,000, then 20% + 15% limited to 30%: 30,000 x 70% |
| M7-4 | non-network | Typhoid, inpatient. Family, admitted 2027-01-03 | no | partial ₹27,795 | approve ₹32,700 | partial ₹27,795, inpatient | 32,700 x 85% |
| M7-5 | non-network | The client's own example: 50,000 after deductions. Senior, admitted 2027-01-10 | no | partial ₹35,000 | partial ₹40,000 | partial ₹35,000, inpatient | 20% + 15% = 35%, limited to 30%: 50,000 x 70% |
| M7-6 | both | Chemotherapy day-care outside the network, aged 64, with a non-payable item. Smart, admitted 2027-03-02 | no | partial ₹37,500 | partial ₹45,000 | partial ₹37,500, daycare | 55,000 less 5,000 non-payable, then 10% + 15%: 50,000 x 75% |
| M7-7 | cut-off | Day-care outside the network, admitted one day before the new rules. Family, admitted 2026-12-31 | no | partial ₹20,700 | partial ₹20,700 | partial ₹20,700, inpatient | Old rules: 6,000 + 2,200 + 8,400 + 4,100 |
| M7-8 | day-care | Lithotripsy inside the 24-month waiting period. Family, admitted 2027-01-20 | no | reject ₹0 | reject ₹0 | reject ₹0, daycare | Clause 3.2: cover for kidney stones starts on 2028-02-01 |
| M7-9 | cut-off | Inpatient inside the network, admitted on the first day of the new rules. Senior, admitted 2027-01-01 | yes | partial ₹16,000 | partial ₹16,000 | partial ₹16,000, inpatient | 10,000 + 2,000 + 8,000, then 20% co-pay as before |

People, hospitals and bills are invented. The pictures are cleaner than real scans, so these cases test the rules and the reading of new words, not difficult photos. Version 1.1 had no claim type, so it is scored as if it had always answered inpatient.
