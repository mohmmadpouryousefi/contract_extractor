# Contract Extractor

[![CI](https://github.com/mohmmadpouryousefi/contract_extractor/actions/workflows/ci.yml/badge.svg)](https://github.com/mohmmadpouryousefi/contract_extractor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Turns a commercial contract into validated JSON (parties, key dates, governing law, termination rights), backs every value with a quote from the contract (96% verbatim on the test set), and measures accuracy against expert legal labels.

| Held-out accuracy | Cost | Speed |
| :---: | :---: | :---: |
| **F1 0.83** on 50 unseen contracts | **≈ $0.005** per contract | **1.9 s** per contract |

<sub>`gemini-3.5-flash-lite`, final prompt (v2); evaluation frozen before the test run; 95% CI 0.73 – 0.92. Cost at list prices checked 2026-12-11; speed is the median latency.</sub>

**Example output** (a real test-set contract, all six fields correct against the expert labels; abridged to four fields, one quote shortened):

```json
{
  "parties": {
    "value": [
      {"name": "JingWei HengTong Technology (ShenZhen) Co., Ltd.", "alias": null},
      {"name": "ShenZhen JingWei Communication Co., Ltd.", "alias": null}
    ],
    "quote": "This Intellectual Property Agreement ... between the following two parties: Party A: JingWei HengTong Technology (ShenZhen) Co., Ltd. ..."
  },
  "expiration_date": {
    "value": {"year": 2012, "month": 2, "day": 8},
    "quote": "The term of this Agreement is five (5) years unless the early termination in accordance with this Agreement."
  },
  "governing_law": {
    "value": "PRC",
    "quote": "The validity, implementation and interpretation of this Agreement shall be governed by the laws of PRC."
  },
  "termination_for_convenience": {
    "value": true,
    "quote": "During the term of this Agreement, Party A may terminate this Agreement at any time with a written notice to Party B 30 days before such termination."
  }
}
```

The expiration date isn't written in the contract: the model computed it from the agreement date (February 8, 2007) and the five-year term, and the quote shows where the term comes from.

**Try it on one contract** (needs a [Gemini API key](https://aistudio.google.com/apikey)):

```bash
uv sync
echo "GEMINI_API_KEY=..." > .env
uv run python scripts/extract_one.py path/to/contract.txt > result.json
```

## Results in detail

- **Held-out test: micro F1 0.83 (95% CI 0.73 – 0.92)** on 50 contracts, 3 runs, with `gemini-3.5-flash-lite` and the final prompt (v2). The evaluation was frozen and committed before the run. Cost is about $0.23 per 50 contracts, at 1.9 s per contract (median).
- **Dev → test drop (0.93 → 0.83) has two specific causes.** In one 45-party contract the model gave short names instead of legal names (parties 0.98 → 0.76), and contracts with no end date were returned as null instead of "perpetual" (expiration 0.81 → 0.64). The other four fields stayed within a few points or improved.
- **Second held-out check: micro F1 0.89 (95% CI 0.87 – 0.91)** on the 130 contracts left over after the dev/test split, 3 runs, same prompt and frozen scorer. Consistent with test (the CIs overlap).
- **Disagreement between runs is a precise but partial review flag.** On test, all 17 answers that changed between runs were wrong at least once, but they cover only 17 of the 51 errors. On the fresh set it catches less: 23 of 140 errors. As frozen, 23 of 26 changed answers were wrong at least once; with the corrected run comparison it is 23 of 23 (see the correction below). The other errors are wrong the same way every time.
- **Label-free review flags beat random but miss most errors.** Six signals (run disagreement, quote checks, cross-field and text checks), frozen before scoring: on the 130 fresh contracts they send 7% of fields to review and catch 15% of errors (precision 0.37), about 2× random. Test had suggested 30%. Most errors are consistent misreadings with real quotes, such as copying the agreement date into effective_date. Details in [`notes/review_flags.md`](notes/review_flags.md).
- **No invented evidence.** 627 of 653 supporting quotes appear verbatim in the contract, and the 4 not found are abridged real clauses. The errors are misreadings of the right text, so quote checks alone can't catch them.
- **Prompt changes were judged by 3 runs and criteria set in advance.** v2 beat v1.1 (paired difference +0.041, 95% CI +0.018 – +0.067). **v3 was rejected** by its pre-set criterion: it fixed 1 of its 3 target errors and broke 2 answers v2 always got right.

> **Status:** core work done; one optional item left (see [Roadmap](#roadmap)). The full dev-set history (prompt versions, stability, error analysis, the v3 experiment) is in [`notes/dev_iterations.md`](notes/dev_iterations.md).

## Why this project

Most company data sits in unstructured documents such as contracts, invoices and forms. Turning a contract into clean JSON is easy to demo and hard to do reliably. This project focuses on the reliable part: a schema the output must pass, evidence for every value, and an evaluation that shows where the system fails and why.

## Data

[CUAD v1](https://www.atticusprojectai.org/cuad) (Contract Understanding Atticus Dataset): 510 commercial contracts labeled by legal experts across 41 clause categories, CC BY 4.0.

- The Hugging Face copy contains plain text for 200 of the 510 contracts; this project uses those 200.
- Split with a fixed seed: **dev = 20** contracts (used to iterate on prompts), **test = 50** (held out for the final score), 130 fresh (used once, at the end, to measure the review flags).
- Contract length: median ≈ 8.7k tokens, max ≈ 84k tokens.

## Extracted fields

| Field                         | Type                          | Labeled in % of contracts |
| ----------------------------- | ----------------------------- | ------------------------- |
| `parties`                     | list of `{name, alias}`       | 100%                      |
| `agreement_date`              | partial date                  | 92%                       |
| `effective_date`              | partial date                  | 76%                       |
| `expiration_date`             | partial date or `"perpetual"` | 81%                       |
| `governing_law`               | place name(s)                 | 86%                       |
| `termination_for_convenience` | boolean                       | 36% (yes)                 |

The fields mix four data types and a wide range of coverage. That makes per-field results informative: the system has to extract values when they exist and return `null` when they don't.

## Pipeline

```
contract text ──► Gemini (structured output, JSON Schema from Pydantic)
                        │
                        ▼
              Pydantic validation ──► schema_error (logged, counted as missed)
                        │
                        ▼
           result cached per contract (data/runs/<model>__<prompt_version>/)
                        │
                        ├──► field-level evaluation vs. CUAD labels ──► metrics + error CSV
                        │
                        └──► quote verification vs. contract text ──► grounded / not found
```

- Every field is returned as `{value, quote}`: the value plus the sentence it came from, copied from the contract.
- Each run is stored under `model__prompt_version`, so results of different prompts and models stay comparable.
- The runner retries transient API errors (429/500/503) with backoff and skips contracts that already have a result.

## Design decisions

| Decision                                                    | Reason                                                                                                                                                                                 |
| ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Send the whole contract, no chunking                        | The longest contract (~84k tokens) fits in the context window. Splitting risks losing links between clauses (e.g. a term defined relative to the Effective Date).                      |
| **Partial dates** (`year` required, `month`/`day` optional) | CUAD has dates like `[]/[]/2015`. A full `date` type would force the model to invent a month and day.                                                                                  |
| `quote` for every field                                     | Makes each value checkable against the source, automatically (see [Test set result](#test-set-result-held-out-50-contracts)).                                                                         |
| `"perpetual"` as a one-value `enum`, not `const`            | Gemini ignored `const`, and the model returned a free string (`"2009-10-12"`). Pydantic validation caught it. Lesson: check which JSON Schema features the provider actually supports. |
| Two-digit years: `≤ 30 → 20xx`, otherwise `19xx`            | CUAD contracts date from the 1990s to 2020.                                                                                                                                            |
| 15 of 1,200 gold labels excluded from scoring               | Unfilled templates (`dated ____, 20__`): the correct answer is undefined, so scoring them would add noise.                                                                             |
| **Gold labels are never edited**                            | Fixing only the labels where the model disagrees inflates the score (confirmation bias). Suspected label errors are logged separately instead.                                         |

## Evaluation

For each contract and field:

| Gold   | Model           | Counted as    |
| ------ | --------------- | ------------- |
| value  | same value      | TP            |
| value  | `null`          | FN            |
| `null` | value           | FP            |
| value  | different value | FP **and** FN |
| `null` | `null`          | TN            |

Precision = TP / (TP + FP), recall = TP / (TP + FN). `parties` is counted per party; all other fields per contract. Contracts that fail (API or schema error) count as "nothing predicted", not as excluded.

The matching rules cover **format differences only**:

- **Party names:** lowercased, punctuation and suffixes (Inc, Ltd, LLC, …) removed. Containment or spelling similarity ≥ 0.9 counts as a match, and best pairs are matched first, so a parent company can't take a subsidiary's match.
- **Dates:** only the parts present in the gold label are compared.
- **Governing law:** compared as sets of places (`England, United Kingdom; Wales, United Kingdom` = `England and Wales`).

`"English"` vs. `"England"` is deliberately **not** accepted. A downstream system expecting a jurisdiction would break on it.

## Test set result (held-out, 50 contracts)

v2 was run 3 times on the 50 test contracts. The evaluation was frozen and committed first, and nothing was changed after the scores were seen. **This is the project's real accuracy number.**

| Field                       | Dev, v2 (20 contracts) | **Test, v2 (50 contracts)** |
| --------------------------- | ---------------------- | --------------------------- |
| parties                     | 0.98 [0.98 – 0.98]     | 0.76 [0.76 – 0.77]          |
| agreement_date              | 1.00 [1.00 – 1.00]     | 0.96 [0.95 – 0.98]          |
| effective_date              | 0.92 [0.89 – 0.96]     | 0.91 [0.90 – 0.91]          |
| expiration_date             | 0.81 [0.78 – 0.82]     | 0.64 [0.64 – 0.64]          |
| governing_law               | 0.88 [0.86 – 0.91]     | 0.96 [0.96 – 0.96]          |
| termination_for_convenience | 0.86 [0.84 – 0.89]     | 0.85 [0.84 – 0.87]          |
| **micro**                   | **0.93 [0.92 – 0.94]** | **0.83 [0.83 – 0.83]**      |

F1, mean [min – max] over 3 runs. **Micro F1 with a 95% bootstrap CI over contracts: 0.83 [0.73 – 0.92].** All 150 requests succeeded. Cost is about $0.23 per run of 50 contracts (534k input / 29k output tokens), with latency p50 1.9 s and p95 2.6–3.0 s.

**Where the drop from dev comes from:**

- **parties (0.98 → 0.76) is mostly one contract.** Parties are counted per party, and one construction agreement between telecom carriers (TELEGLOBE) has 45 of the 155 gold parties in the test set. The model listed 26 of them under their defined short names ("Advantel", "C&W", "JT", "KT") instead of their full legal names, which gives 13 TP, 13 FP and 32 FN in that contract alone. This one contract also explains most of the wide CI. *Sensitivity only, not the score:* without it, micro F1 would be 0.89. The other party errors include 3–4 label-parsing artifacts (sentences such as "Each of the foregoing parties is referred to herein as a 'Party'" parsed as a party name). There is also one disputed label: in an affiliate letter agreement the model lists the individual shareholders who sign as "the undersigned", while CUAD lists the merger companies.
- **expiration_date (0.81 → 0.64): missing "perpetual" is the main error.** 9 of the 15 misses are contracts that CUAD labels perpetual, where the model returns null. This is the same error as WPPPLC on dev, which v2's explicit instruction didn't fix. It turns out to be systematic, not a one-off. Two more errors come from gold conversion: the two-digit-year rule turns CUAD's `12/31/34` into 1934, while the contract says "December 31, 2034".
- **governing_law improved (0.88 → 0.96)** and the other fields held steady, so the dev-to-test gap is not uniform overfitting. It concentrates in two fields with specific causes.

**Instability on test**, measured once as planned: 17 of 296 contract-fields are unstable, and **all 17** have an error (precision 100%, vs. 86% on dev). They cover 17 of the 51 contract-fields with any error (recall 33%, vs. 43% on dev). Wrong-run rate is 12% for stable answers and 57% for unstable ones. The finding holds: disagreement between runs is a reliable flag that catches only about a third of the errors.

**Correction (ce3df35), after the fresh-set result:** the run-to-run comparison counted answers the scorer treats as identical (party spellings it matches at ≥ 0.9, false vs. null) as different. Stability now compares every pair of runs with the scorer's own matching. Scoring isn't touched, so **no F1 score changes**. Test is unchanged (17 of 51 above). Dev v2 goes from 6 of 7 unstable cells with an error to 6 of 6, and the fresh set from 23 of 26 to 23 of 23. The numbers above are the frozen record; old and new figures for every split are in [`notes/review_flags.md`](notes/review_flags.md#correction-pairwise-run-to-run-comparison-ce3df35).

**Quote verification on test:** each quote is normalized (whitespace, case, quote characters) and looked up in the contract, first exactly and then fuzzily (`rapidfuzz` partial ratio ≥ 90). 627 of 653 quotes are verified, 22 near and 4 not found. All 4 are termination clauses that the model shortened with "..." or "[...]". The text is real but abridged, which breaks the copy-character-for-character rule; no evidence was invented.

Known label and conversion issues found on test are logged in `notes/error_analysis.md` and **not fixed**. Fixing them now would be tuning on the test set. The test set is now used up, so no further prompt changes will be scored on it.

## How the prompt was developed (dev set, 20 contracts)

Each version was run 3 times on dev. Micro F1, mean [min – max] over runs:

| Prompt | What changed                                              | Micro F1 (dev)         | Decision |
| ------ | --------------------------------------------------------- | ---------------------- | -------- |
| v1.1   | Baseline prompt, schema fix (`const` → `enum`)             | 0.89 [0.88 – 0.90]     | –        |
| v2     | Precise field definitions written from error analysis      | **0.93 [0.92 – 0.94]** | **kept** |
| v3     | v2 plus three rules for errors that are wrong in all 3 runs | 0.92 [0.91 – 0.92]     | rejected |

What dev taught:
- **A single run misleads.** A 0.96 → 0.89 "regression" in `effective_date` turned out to be one contract that flips between runs.
- **Some instructions don't stick.** "England, not English" and the definition of "perpetual" are ignored in some or all runs, however they're worded.
- **Prompt rules have side effects.** v3's rules changed answers on fields and contracts they don't mention.
- **Some labels are wrong.** Suspected CUAD label errors are logged and kept in the score, never fixed.

Details for every version, the per-contract v3 analysis and all error evidence: [`notes/dev_iterations.md`](notes/dev_iterations.md) and [`notes/error_analysis.md`](notes/error_analysis.md).

## Project structure

```
src/contract_extractor/
  schema.py      Pydantic schema (sent to the model as JSON Schema)
  gold.py        converts CUAD labels into the schema's format
  prompts.py     every prompt version ever run (never edited, only added)
  extract.py     Gemini call for a given prompt version
  evaluate.py    matching rules and TP/FP/FN scoring
  verify.py      quote normalization and matching against the contract text
  flags.py       label-free review flags (disagreement, quote, cross-field and text checks)
  pricing.py     token prices per 1M, for cost estimates (no script calls it at the moment)
scripts/
  download_data.py
  extract_one.py       one contract -> JSON on stdout
  run_extraction.py
  evaluate.py
  verify_quotes.py
  compare_runs.py      score spread and answer stability across repeated runs
  flag_review.py       review flags vs. scored errors: fields flagged, errors caught
tests/
  test_evaluate.py     matching and scoring rules, canonical answers, bootstrap
  test_flags.py        the six review-flag signals
notebooks/
  01_explore.ipynb       data exploration, gold labels, dev/test split
  02_inspect_runs.ipynb  side-by-side inspection and error analysis
notes/
  dev_iterations.md      prompt versions v1 → v3 on dev: scores, stability, error analysis, v3 experiment
  error_analysis.md      every analyzed error with evidence
  results.md             run-by-run comparison tables
  review_flags.md        review-flag protocol and results on dev, test and the fresh set
```

## How to run

The gold labels (`data/processed/gold.jsonl`) and every run's results (`data/runs/`) are committed, so the scores above can be checked without an API key or the raw data:

```bash
uv sync
uv run pytest                       # unit tests for the matching/scoring rules and the review flags
uv run python scripts/evaluate.py --run gemini-3.5-flash-lite__v2 --split dev
uv run python scripts/compare_runs.py --runs gemini-3.5-flash-lite__v1.1 gemini-3.5-flash-lite__v2 --split dev
```

Quote verification, the review flags and new extractions need the raw contract text:

```bash
uv run python scripts/download_data.py   # raw CUAD text, not committed
uv run python scripts/verify_quotes.py --run gemini-3.5-flash-lite__v2 --split dev
uv run python scripts/flag_review.py --base gemini-3.5-flash-lite__v2 --split unused   # needs the __r2, __r3 repeats

echo "GEMINI_API_KEY=..." > .env
uv run python scripts/extract_one.py "data/raw/cuad/CUAD_v1/full_contract_txt/Part_I/<file>.txt"   # one contract
# optional: re-run notebooks/01_explore.ipynb to rebuild gold.jsonl
uv run python scripts/run_extraction.py --model gemini-3.5-flash-lite --prompt v2 --split dev --repeat 3
uv run python scripts/evaluate.py --run gemini-3.5-flash-lite__v2 --split dev
uv run python scripts/compare_runs.py --runs gemini-3.5-flash-lite__v1.1 gemini-3.5-flash-lite__v2 --split dev
```

## Roadmap

- [x] Schema-validated extraction with a quote for every value; field-level evaluation against CUAD
- [x] Quote verification: every quote is checked against the contract text
- [x] Repeated runs (3×) per prompt version; run disagreement measured as an error signal
- [x] Prompt v2 (kept) and v3 (rejected by its pre-set criterion), see [`notes/dev_iterations.md`](notes/dev_iterations.md)
- [x] Evaluation frozen before test: unit tests for the matching rules, bootstrap CIs over contracts
- [x] **Final score on the held-out test set: micro F1 0.83 [95% CI 0.73 – 0.92]**
- [x] Review flags without labels: six signals (run disagreement, quote checks, date order, metadata quotes, governing-law conflicts, missing term), frozen before scoring. On the 130 fresh contracts they flag 7% of fields and catch 15% of errors (precision 0.37), about 2× random; test, whose errors had already been read, suggested 30%. See [`notes/review_flags.md`](notes/review_flags.md)
- [ ] (Optional) PDF path on the 20 dev contracts: text vs. sending the PDF to a multimodal model
- [x] Cleanup: remove `repeat-runs-update/` and the model-comparison leftovers, fix ruff warnings

Next: a contract Q&A agent built on this extractor (separate repo, link when public).

## License and attribution

The code is MIT-licensed ([LICENSE](LICENSE)). The data is not covered by it: CUAD is © The Atticus Project, licensed under CC BY 4.0. Hendrycks et al., _CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review_, NeurIPS 2021.