# Policy analysis

Three one-page wordings. Every value below is matched out of the PDF text when the server starts (`services/policy/catalog.py`). If the wording changes so that a value cannot be read, the server refuses to start.

| Rule | Clause (page 1) | Smart Health | Family Floater | Senior Care |
|---|---|---|---|---|
| Room rent per day | 4.1 | 1% of sum insured | ₹6,000 | ₹5,000 |
| ICU per day | 4.1 | 2% of sum insured | ₹12,000 | ₹10,000 |
| Proportionate deduction | 4.2 | same in all three | | |
| Cataract, per eye | 4.3 | ₹40,000 | ₹35,000 | ₹30,000 |
| Co-payment | 6.1 | 10% from age 61 at admission | none | 20% on every claim |
| Initial waiting period | 3.1 | 30 days, not for accidents | same | same |
| Specific waiting period | 3.2 | 24 months: cataract, inguinal hernia, knee replacement, hysterectomy, kidney stones | same | same |
| Non-payable items | 5.1 | 8 named items | same | same |

## Order of calculation

The order comes from the wording: 4.3 applies "after other deductions" and 6.1 "after all other deductions and sub-limits".

waiting periods and exclusions → non-payables (5.1) → room limit (4.1) → proportion (4.2) → cataract cap (4.3) → sum insured (1.3) → co-payment (6.1)

Clause 4.2 names five heads: nursing, doctor visits, surgeon, anaesthetist, OT. Pharmacy, implants, consumables and diagnostics are "not reduced".

## Where the wording is unclear

| Question | What we do |
|---|---|
| Annexure II (day care list) is referenced but not supplied | Not applied. Nothing is rejected for a stay under 24 hours |
| Clause 1.3: earlier claims in the policy year are unknown | Cap at the full sum insured; the core offers no balance |
| Clause 3.1 "accidents": cause of injury is not on the documents | Fractures and injuries count as accidents, and the claim is marked for review |
| Clause 7.1: 30-day submission limit | Not enforced: the submission date is not in the data |
| Bill item named nowhere in the policy | Paid in full by the rules, always marked for review |
| Clause 5.2 exclusions | Matched on diagnosis text and marked for review |
