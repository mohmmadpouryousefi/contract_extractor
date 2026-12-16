# Review flags: protocol

Goal: decide, without gold labels, which extracted fields a human should check. The measure is how many errors the flags catch relative to how many fields they send to review.

This protocol and the flag rules were written **before** any flag was scored on test. Results go in the sections at the end.

## Setup

- **Unit:** one contract-field cell (6 fields per contract; cells in `skip_fields` are left out, as in scoring).
- **Answer shipped to the user:** run 1 of v2 (`gemini-3.5-flash-lite__v2`). Runs 2 and 3 only feed the disagreement signal.
- **Error:** run 1's outcome for the cell is not `correct` (missed, extra or wrong). For `parties`, any missed or extra party makes the cell an error. Suspected label errors stay errors: they are reported as unflagged errors, not excluded.
- **Flags read only** the extraction JSONs and the contract text, never `gold.jsonl` (`src/contract_extractor/flags.py`).

## Metrics

- **Flag rate:** flagged cells / all cells (the human review load).
- **Recall:** flagged error cells / all error cells.
- **Precision:** flagged error cells / flagged cells.
- **Baseline:** flagging X% of cells at random catches about X% of errors, so a flag is only useful if its recall is clearly above its flag rate.
- Each signal is reported alone, then cumulatively in the order listed below (disagreement first, because it was already measured).

## Signals and the dev case that motivated each

| # | Signal | Fires when | Motivating dev case |
| - | ------ | ---------- | ------------------- |
| 1 | `disagreement` | The canonical answer differs between runs 1–3 (same normalization as scoring). Also reported for runs 1–2 only, the cheaper "run twice" setup. | v2 stability on dev: 6 of 7 unstable cells were errors. |
| 2 | `quote` | Run 1 has a value but its quote is `not_found`, `near` or missing, or the quote doesn't mention the value (`value_in_quote == False`, governing law and parties only). | v3 IntlFastFood quote "State of New Location: York"; WPPPLC "English law" quote for value "England". |
| 3 | `date_order` | Run 1's expiration date is before its effective or agreement date (compared on the parts both dates have). | Design-only check (none on dev in v2). |
| 4 | `metadata_quote` | The quote is filing metadata, such as the EDGAR page footer `Source: COMPANY, FORM, date`. | v3 SouthernStar agreement_date taken from the footer. |
| 5 | `law_conflict` | The contract states a governing-law place ("laws of [the State of] X", "Governing Law: X") that is not in run 1's answer, ignoring "organized/incorporated/existing under the laws of". | IntlFastFood: body clause Florida, summary table New York. |
| 6 | `null_term` | Run 1's expiration date is null but the text has a term clause: a stated duration of the agreement ("term of this Agreement shall be eighteen (18) months") or termination by notice with no fixed term ("may be terminated by either party giving … notice"). | ON2 (18 months, null); WPPPLC (terminable by notice, CUAD: perpetual, null). |

**Left out on purpose:** patterns first seen in the test errors (a defined short name used as a party name, individual signers listed as parties, quotes shortened with "..."). Using them would make a test measurement circular. They can be added later as clearly labelled test-informed signals, measured only on a fresh set.

## Caveats, stated in advance

- **Dev results are in-sample.** Signals 5 and 6 were written for specific dev cells, and dev has only about 12 error cells in run 1. Dev recall will look high and is not evidence.
- **The test measurement is not fully clean.** The flags were fixed before scoring on test, but the test errors had already been read in detail. The test number is reported as secondary.
- **The clean number needs a fresh set:** 3 v2 runs on the 130 unused contracts (about 1.9M input tokens, roughly $2.20).

## Result on dev (in-sample, not evidence)

v2, 20 contracts, 117 contract-fields, 12 errors in run 1 (`scripts/flag_review.py --base gemini-3.5-flash-lite__v2 --split dev`).

| Signal (alone)                 | Flagged | Errors caught | Precision |
| ------------------------------ | ------- | ------------- | --------- |
| disagreement (runs 1–3)        | 7       | 4             | 0.57      |
| disagreement (runs 1–2 only)   | 4       | 2             | 0.50      |
| quote                          | 0       | 0             | –         |
| date_order                     | 0       | 0             | –         |
| metadata_quote                 | 0       | 0             | –         |
| law_conflict                   | 1       | 1             | 1.00      |
| null_term                      | 2       | 2             | 1.00      |
| **all signals**                | **10 (9% of fields)** | **7 of 12 (58%)** | **0.70** |

Unflagged errors: GLOBALTECH, SouthernStar parties and Usio (suspected label errors); ATMOS termination (CUAD labels the same clause the other way in FTE); Cerence effective_date (a real miss).

Sanity check on v3 (dev): `quote` catches the corrupted IntlFastFood quote, and `metadata_quote` catches the SouthernStar EDGAR footer. On dev, `governing_law_places` finds no wrong places: IntlFastFood is the only contract where it finds two.

**Flag rules frozen here** (16 unit tests in `tests/test_flags.py`; 42 across both test files at 6063834). Next comes the test measurement, then optionally the fresh set.

## Result on test (secondary: rules frozen before scoring, but test errors had been read)

v2, 50 contracts, 296 contract-fields, 46 errors in run 1. Rules as committed in 6063834, unchanged.

| Signal (alone)                 | Flagged | Errors caught | Precision |
| ------------------------------ | ------- | ------------- | --------- |
| disagreement (runs 1–3)        | 17      | 12            | 0.71      |
| disagreement (runs 1–2 only)   | 12      | 10            | 0.83      |
| quote                          | 8       | 2             | 0.25      |
| date_order                     | 0       | 0             | –         |
| metadata_quote                 | 0       | 0             | –         |
| law_conflict                   | 4       | 0             | 0.00      |
| null_term                      | 1       | 1             | 1.00      |
| **all signals**                | **28 (9% of fields)** | **14 of 46 (30%)** | **0.50** |

Random flags at a 9% rate would catch about 9% of errors, so the flags are about 3× better than random. Still, 70% of errors pass unflagged.

- **Disagreement carries the result.** 12 of the 14 caught errors are flagged by it alone. With only 2 runs it is cheaper and more precise (0.83) and still catches 10.
- **`null_term` generalized poorly:** 1 catch, while 8 test errors are missed "perpetual". Those contracts' wording doesn't match the dev-derived patterns.
- **`law_conflict` produced 4 false alarms and no catches.** These are parser gaps, not conflicts: "People's Republic of China" is cut to "people s republic", "laws of this Agreement" is read as a place, and "laws of Canada" next to "Province of Ontario" is counted as a separate place. Known detector bugs, left unfixed so the fresh set measures the committed rules.
- **`quote`:** 8 flags, 2 errors. Most flags are "near" quotes on correct answers (abridged or slightly reformatted text).
- **Unflagged errors are mostly consistent misreadings:** missed "perpetual" (8), termination for convenience (6: five predicted true where CUAD says no, one missed), short names or extra and missing parties, plus the known label issues (two-digit years, parsing artifacts).

## Result on the fresh set (primary: 130 contracts never used for tuning or read for errors)

v2, 3 runs on the 130 unused contracts, 772 contract-fields, 127 errors in run 1. Flag rules and scorer as committed in 6063834, unchanged. All 390 requests ended `ok` (41 needed a re-run after `429` quota and `503` errors). Cost about $0.71 per run. Extraction on this set: micro F1 **0.889 [95% CI 0.867 – 0.909]** (3 runs pooled; each run 0.89).

| Signal (alone)                 | Flagged | Errors caught | Precision | Test precision |
| ------------------------------ | ------- | ------------- | --------- | -------------- |
| disagreement (runs 1–3)        | 26      | 10            | 0.38      | 0.71           |
| disagreement (runs 1–2 only)   | 18      | 7             | 0.39      | 0.83           |
| quote                          | 15      | 5             | 0.33      | 0.25           |
| date_order                     | 0       | 0             | –         | –              |
| metadata_quote                 | 0       | 0             | –         | –              |
| law_conflict                   | 6       | 2             | 0.33      | 0.00           |
| null_term                      | 6       | 3             | 0.50      | 1.00           |
| **all signals**                | **52 (7% of fields)** | **19 of 127 (15%)** | **0.37** | **0.50** |

Random flags at a 7% rate would catch about 7% of errors, so the flags are about 2× better than random (test: 3×). 85% of errors pass unflagged.

- **Test overstated the flags.** Recall halves (30% → 15%) and precision drops (0.50 → 0.37). This is the number to quote; the test number was secondary from the start.
- **Disagreement is weaker as a flag on the shipped answer.** The runs disagree on 26 cells (3%, test 6%). 23 of the 26 have an error in at least one run (88%, test 100%), but run 1 is the wrong one in only 10: often a single other run strays while run 1 is right. Measured the README way (any run wrong), instability covers 23 of 140 error cells (16%, test 33%); wrong-run rate 16% for stable cells, 46% for unstable ones. Two runs flag 18 cells at the same precision as three. (The 88% vs. 100% contrast is mostly a counting artifact; see the sensitivity check below.)
- **The other signals add about as much as disagreement:** 9 more catches (quote 5, null_term 3, law_conflict 1 beyond the cells already flagged). One `law_conflict` catch is a gold typo (NUVEEN, gold "Massachussets"), so it found a label error, not a model error. The other 4 `law_conflict` flags are on correct answers.
- **`date_order` and `metadata_quote` never fired** on test or the fresh set (180 contracts). They cost nothing but have shown no value outside the dev cases that motivated them.
- **`null_term` still misses most "perpetual":** 13 missed "perpetual" in run 1, 2 flagged. Its other 4 flags: 3 correct nulls and 1 missed 2021 end date.

**The 108 unflagged errors are consistent misreadings that no signal sees:**

- **effective_date, 21 extra.** In 20 of them the model copies the agreement date into effective_date where CUAD leaves effective_date empty. Only 1 of the 20 quotes mentions "effective" (RitterPharmaceuticals, "Effective Date shall mean May 1, 2016", which looks like a CUAD gap); the rest are "made and entered into" or "dated as of" openings. This is the largest single class and was not visible on dev or test. The answer is the same in all runs, so nothing fires.
- **expiration_date:** 11 missed "perpetual", as on test.
- **termination_for_convenience, 13:** 9 predicted true where CUAD says no, 4 missed. Same pattern as test.
- **parties, 24, about 10 of them label artifacts visible in the gold:** a typo (KIROMIC: gold "Kriomic", contract "Kiromic"); combined or duplicated entries (Conformis "Stryker and Conformis", Transphorm "… Parties", Electrameccanica, BorrowMoney); template placeholders that `skip_fields` doesn't catch (PfHospitality "[]", Lucid "[*]"); and three contracts with no gold parties although the contract names them (Elandia, Hubei Minkang, Dragon Systems; checked in the text). One more is a format difference the frozen scorer doesn't normalize ("&" vs. "and", Babcock & Wilcox).
- **governing_law, 7:** "England" vs. "English law" / "England and Wales" (counted wrong by design), 3 places given where CUAD has no label, 1 missed, 1 partial ("Delaware" for "Delaware, Illinois").

*Sensitivity only, not the result:* without those 11 label and scorer artifacts, recall is 19 of 116 (16%). The conclusion doesn't change. The label issues are logged here and **not fixed**.

**Conclusion.** Label-free flags beat random but catch a small minority of errors. Most errors are systematic misreadings (effective = agreement date, missed "perpetual", termination for convenience read too broadly) that are stable across runs and backed by real quotes, so disagreement and quote checks can't see them. Running twice and checking quotes is the cheap part worth keeping. Catching the rest would need field-specific checks, designed on dev and measured on new data. All 200 contracts with text have now been read for errors, so no clean data is left in this corpus for another measurement.

## Sensitivity check: canonical() vs. the matching rules (found after the fresh-set result)

**The bug.** `score_field` maps `termination_for_convenience` False and None to the same answer ("not present"), but `canonical()` kept them apart. So runs answering `[false, null, false]` score identically yet counted as a disagreement. This breaks the rule that `canonical()` agrees with the matching rules. It affects stability and the `disagreement` flag only, never F1. Fixed in 9c74dcb, with tests. The primary results above come from the frozen code (6063834) and stay as reported. The committed `stability_unused.csv` and `review_flags_unused.csv` are that record; re-running with current code reproduces the numbers below.

**How often:** once. Re-running evaluate, compare_runs and flag_review on every split changes exactly one cell: Cardlytics Maintenance Agreement2 on the fresh set (`[null, false, false]`, correct in all 3 runs). Dev and test outputs are unchanged, and so is every `errors_*.csv`.

| Fresh set                              | Frozen code | With fix |
| -------------------------------------- | ----------- | -------- |
| disagreement (runs 1–3)                | 26 / 10 / 0.38 | 25 / 10 / 0.40 |
| disagreement (runs 1–2 only)           | 18 / 7 / 0.39  | 17 / 7 / 0.41  |
| all signals                            | 52 / 19 / 0.37 | 51 / 19 / 0.37 |
| unstable cells wrong in ≥ 1 run        | 23 of 26       | 23 of 25       |
| wrong-run rate, stable / unstable      | 16% / 46%      | 16% / 48%      |

(flagged / errors caught / precision). Recall (15% for all signals, 23 of 140 error cells for instability) doesn't change.

**A second, different mismatch, not fixed:** in parties, `canonical()` compares exact normalized names, while scoring accepts a match at similarity ≥ 0.9 to the gold name. Runs that spell a party slightly differently therefore count as disagreeing even when every run scores the same. This happens in 3 cells, all correct in every run: IntlFastFood on dev ("sp zo o" vs. "sp zo 0", also in v1.1 and v3) and XLI ("RMF Empire" vs. "RMF Empire dba West Coast Customs") and Ritter ("Qualigen" vs. "Qualigen and its Affiliates") on the fresh set. Unlike the false/null case, these are genuinely different strings that the matcher only equates by comparing each to gold, so `canonical()` can't reproduce it without gold. Without these two fresh-set cells as well, instability would be 23 of 23 wrong in ≥ 1 run, the same 100% as test.

**What changes in the reading:** the claim that disagreement is "less precise on the fresh set" in the sense of *any run wrong* was an artifact; changed answers are still almost always wrong somewhere. What holds is lower precision on the *shipped* answer (0.38–0.40 vs. 0.71 on test, because a single other run often strays while run 1 is right) and lower recall (16% vs. 33%).
