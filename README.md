# Contract Extractor

Extracts structured fields from commercial contracts with an LLM, validates the output against a typed schema, and measures accuracy field by field against expert labels.

> **Status:** work in progress. Text pipeline, evaluation, two prompt iterations, quote verification and repeated runs are done on the dev set. Model comparison, the PDF path and the final test-set score are still open (see [Roadmap](#roadmap)).

## Why this project

Most company data sits in unstructured documents such as contracts, invoices and forms. Turning a contract into clean JSON is easy to demo and hard to do reliably. This project focuses on the reliable part: a schema the output must pass, evidence for every value, and an evaluation that shows where the system fails and why.

## Data

[CUAD v1](https://www.atticusprojectai.org/cuad) (Contract Understanding Atticus Dataset): 510 commercial contracts labeled by legal experts across 41 clause categories, CC BY 4.0.

- The Hugging Face copy contains plain text for 200 of the 510 contracts; this project uses those 200.
- Split with a fixed seed: **dev = 20** contracts (used to iterate on prompts), **test = 50** (held out for the final score), 130 unused.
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
| `quote` for every field                                     | Makes each value checkable against the source, automatically (see [Quote verification](#quote-verification)).                                                                         |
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

## Results (dev set, 20 contracts, `gemini-3.5-flash-lite`)

The model's output varies between runs with the same input, so each prompt version was run **3 times**. Scores are F1, shown as mean [min – max] over the runs.

| Field                       | v1.1 (3 runs)      | v2 (3 runs)        |
| --------------------------- | ------------------ | ------------------ |
| parties                     | 0.95 [0.95 – 0.95] | 0.98 [0.98 – 0.98] |
| agreement_date              | 0.89 [0.84 – 0.93] | 1.00 [1.00 – 1.00] |
| effective_date              | 0.93 [0.89 – 0.96] | 0.92 [0.89 – 0.96] |
| expiration_date             | 0.76 [0.75 – 0.77] | 0.81 [0.78 – 0.82] |
| governing_law               | 0.86 [0.86 – 0.86] | 0.88 [0.86 – 0.91] |
| termination_for_convenience | 0.78 [0.78 – 0.78] | 0.86 [0.84 – 0.89] |
| **micro**                   | **0.89 [0.88 – 0.90]** | **0.93 [0.92 – 0.94]** |

v1.1 = baseline prompt (v1) with the schema fix (`const` → `enum`); v2 = precise field definitions from error analysis. The very first run (v1, before the schema fix) scored micro F1 0.86 with one schema error.

**Reading these numbers honestly:**

- **v2 is a real improvement on dev:** the micro ranges don't overlap (0.88–0.90 vs. 0.92–0.94), and neither do they for `parties`, `agreement_date`, `expiration_date` and `termination_for_convenience`.
- **The `effective_date` "regression" seen after one run each was noise:** over 3 runs the two versions are the same (0.93 vs. 0.92, identical ranges). A single run would have led to the wrong conclusion.
- `governing_law` ranges overlap, so no claim either way.
- An earlier version of the evaluation under-counted correct answers (spelling variants, `England and Wales`). Fixing it raised v1.1 from 0.87 to 0.90 with **no change to the model output**. All numbers above use the same, fixed evaluation.
- v2 was written from dev-set errors, so the dev scores are optimistic. The held-out test set gives the real number.

Cost and speed (v2, one run of 20 contracts): 221k input / 13k output tokens; latency p50 2.2 s, p95 4.7 s. The longer v2 prompt adds ~3% input tokens.

## Run-to-run stability as an error signal

For each contract and field, the 3 answers are compared (after the same normalization the evaluation uses). An answer is **unstable** if the runs disagree.

| Prompt | Contract-fields | Unstable | Wrong-run rate, stable | Wrong-run rate, unstable |
| ------ | --------------- | -------- | ---------------------- | ------------------------ |
| v1.1   | 117             | 9        | 13%                    | 48%                      |
| v2     | 117             | 7        | 7%                     | 57%                      |

- **High precision:** in v2, 6 of the 7 unstable answers were wrong in at least one run. The seventh was a party name the model spelled `SP ZO.O` in one run and `SP ZO.0` in another; both count as correct.
- **Moderate recall:** instability catches 6 of the 14 contract-fields with any error in v2. The other 8 are wrong **consistently** (same wrong answer 3 times): the suspected label errors, the internal contradiction, and systematic misreadings. Repeated runs can't see those.
- **Some "fixes" were luck:** v2's rule on conditional termination fixed the INTERSECT contract in the first run, but over 3 runs it is right only 1 time in 3. The rule "England, not English" is followed in 1 of 3 runs.

In production this gives a cheap triage rule that needs no gold labels: run twice, and send disagreements to a human. Consistent errors need a different signal, such as disagreement between two models.

## Quote verification

Every quote is checked against the contract text: whitespace, case and quote characters are normalized, then an exact match is tried, then a fuzzy match (`rapidfuzz` partial ratio ≥ 90). Each extracted value gets a status: `verified`, `near`, `not_found` (possible fabrication) or `no_quote` (value without evidence).

**Result (v2, dev):** all **90 of 90** extracted values have a quote that appears in the contract. All 8 errors where the model returned a value had verified quotes, so the model found the right passage and misread it; it did not invent text.

So quote verification is a necessary safety net but **not sufficient to catch errors** on this data. Interpretation errors need other signals that also work without gold labels: run-to-run consistency, disagreement between models, and cross-field checks (e.g. expiration before effective date).

## Error analysis

v1 → v2 fixed errors that came from **unclear field definitions**, not from the model misreading the text:

- **A perpetual _license_ is not a perpetual _agreement_.** The model marked a contract perpetual because it granted a "perpetual and irrevocable license".
- **Conditional vs. at-will termination.** A right to terminate only after failed price negotiations is not termination for convenience.
- **Date patterns.** "Made and entered into this 1st day of October, 2008" and "dated effective October 3, 2018" were missed as agreement dates.

The **12 field-level errors in the first v2 run** fall into these groups (the repeated runs above show which of them are stable):

| Group                                    | Errors | Example                                                                                                                                                                         |
| ---------------------------------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Suspected CUAD label error               | 4      | "Either Party shall have the right to terminate this Agreement with notice" labeled as _no_ termination for convenience; arbitration venues labeled as governing law.          |
| Explicit instruction followed only sometimes | 2  | "English law" returned as `English` in 2 of 3 runs, although the prompt says "England, not English".                                                                          |
| Date arithmetic                          | 2      | "Eighteen (18) months" from a start date known only to the month is left empty.                                                                                                 |
| Ambiguous definition                     | 2      | Ending a month-to-month renewal by notice counted as termination for convenience.                                                                                               |
| Contradiction inside the contract        | 1      | Body clause says Florida law; a summary table in the same contract says "Governing Law: State of New York". The model took the table; CUAD took the clause.                    |
| Unstable across runs                     | 1      | Signing date vs. later start date for `effective_date`: three different answers in three runs.                                                                                 |

The suspected label errors are kept in the score. The contradiction case shows a design point for production use: when a document contradicts itself, the system should flag it for human review instead of picking one value. Details and evidence for every case are in [`notes/error_analysis.md`](notes/error_analysis.md).

## Project structure

```
src/contract_extractor/
  schema.py      Pydantic schema (sent to the model as JSON Schema)
  gold.py        converts CUAD labels into the schema's format
  prompts.py     every prompt version ever run (never edited, only added)
  extract.py     Gemini call for a given prompt version
  evaluate.py    matching rules and TP/FP/FN scoring
  verify.py      quote normalization and matching against the contract text
scripts/
  download_data.py
  run_extraction.py
  evaluate.py
  verify_quotes.py
  compare_runs.py      score spread and answer stability across repeated runs
notebooks/
  01_explore.ipynb       data exploration, gold labels, dev/test split
  02_inspect_runs.ipynb  side-by-side inspection and error analysis
notes/
  error_analysis.md      every analyzed error with evidence, and candidates for the next prompt
  results.md             run-by-run comparison tables
```

## How to run

The gold labels (`data/processed/gold.jsonl`) and every run's results (`data/runs/`) are committed, so the scores above can be checked without an API key or the raw data:

```bash
uv sync
uv run python scripts/evaluate.py --run gemini-3.5-flash-lite__v2 --split dev
uv run python scripts/compare_runs.py --runs gemini-3.5-flash-lite__v1.1 gemini-3.5-flash-lite__v2 --split dev
```

Quote verification and new extractions need the raw contract text:

```bash
uv run python scripts/download_data.py   # raw CUAD text, not committed
uv run python scripts/verify_quotes.py --run gemini-3.5-flash-lite__v2 --split dev

echo "GEMINI_API_KEY=..." > .env
# optional: re-run notebooks/01_explore.ipynb to rebuild gold.jsonl
uv run python scripts/run_extraction.py --model gemini-3.5-flash-lite --prompt v2 --split dev --repeat 3
uv run python scripts/evaluate.py --run gemini-3.5-flash-lite__v2 --split dev
uv run python scripts/compare_runs.py --runs gemini-3.5-flash-lite__v1.1 gemini-3.5-flash-lite__v2 --split dev
```

## Roadmap

- [x] **Quote verification:** 90/90 quotes grounded; remaining errors are interpretation errors
- [x] Investigate the `effective_date` drop in v2: a single contract that flips between runs
- [x] Repeated runs (3×) per version: v2's gain is real, the `effective_date` drop was noise; instability flags errors with high precision, moderate recall
- [ ] Compare `gemini-3.5-flash-lite` with `gemini-3.8-flash` (accuracy vs. cost and latency); test model disagreement as a signal for consistent errors
- [ ] Prompt v3 from the candidates in `notes/error_analysis.md`, only for errors that are stable across runs
- [ ] PDF path: OCR + LLM vs. sending the PDF to a multimodal model
- [ ] Final score on the held-out test set (50 contracts)

## License and attribution

CUAD is © The Atticus Project, licensed under CC BY 4.0. Hendrycks et al., _CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review_, NeurIPS 2021.