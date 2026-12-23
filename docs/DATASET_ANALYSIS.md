# Dataset analysis

Source: competition ZIP `starr_claims_v1` (already extracted into `dataset/`, only ever read).

| Item | Finding |
|---|---|
| Claims | 60 (`CLM001`–`CLM060`), 58 different policy numbers |
| Files | 286: 144 PDF, 142 JPG, every PDF has one page |
| Searchable PDFs | None. All 144 are image-only scans, so OCR is required for everything |
| Photos | Coloured table border, 0–5° skew, speckle noise |
| Handwriting | Prescriptions only, English, script-style. No Hindi text exists in the pack |
| Gold set | First 20 claims: 7 approve, 11 partial, 2 query, 0 reject |

File names say nothing about content (`scan_01.pdf` can be a bill, a summary or a lab report), so documents are classified by their text.

## What is wrong on purpose

| Pattern | Claims |
|---|---|
| Same bill scanned twice in one claim | 11 bills across the pack, e.g. CLM007, CLM019, CLM024, CLM026 |
| Same bill in two claims | CLM004 and CLM032; CLM021 and CLM056 |
| Printed total differs from line items | CLM008, CLM041 |
| Discharge before admission | CLM016 |
| Summary names another person and age | CLM023, CLM049 |

## Facts about gold that shaped the rules

1. **Rounding.** Amounts match only if each line is rounded to the rupee before adding (CLM010: 1,778 + 2,667, not 4,444).
2. **Approve or partial.** Gold approves claims whose only deduction is small non-payables: up to 1.5% of the bill. The next case is 9.1% and is partial. The true cut-off is not stated anywhere; we use **5%** (`non_payable_tolerance_percent` in `rules.json`). CLM047, CLM048, CLM054 and CLM057 (1.7–3.8%) depend on this choice.
3. **Total billed on a tampered bill.** For CLM008 gold expects the sum of the line items, not the printed total. We report the sum and keep the printed total next to it.
4. **CLM016 discharge date.** Gold says 2026-10-17. Both documents print 2026-10-14. We report 2026-10-14, show the implied date as fraud evidence, and accept the scoring miss.
5. **Query claims still have a payable amount**: what the rules give if the documents are accepted.

## OCR behaviour

Mean text confidence is about 0.96. Systematic errors, and how each is handled:

| Error | Handling |
|---|---|
| Capital I read as l ("lyer") | Name corrected only if it equals the core member name apart from confusable glyphs; raw text kept |
| Dropped spaces ("Acuteappendicitis") | Split using a fixed vocabulary; letters never change |
| One character of a bill number misread | Repeat scans are matched on digits or on the full list of charges |
| 0 read as o in amounts | Normalised only inside amounts and dates |
