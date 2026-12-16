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

**Flag rules frozen here** (42 unit tests in `tests/test_flags.py`). Next comes the test measurement, then optionally the fresh set.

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
