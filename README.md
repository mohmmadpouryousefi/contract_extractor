# Contract Extractor

Extracts structured fields from commercial contracts with an LLM, validates the output against a typed schema, and measures accuracy field by field against expert labels.

> **Status:** work in progress. Text pipeline, evaluation, three prompt iterations (v2 is the best; v3 brought no gain), quote verification and repeated runs are done. **Held-out test score (v2, 50 contracts): micro F1 0.83, 95% CI 0.73 – 0.92.** Next: flags for human review (see [Roadmap](#roadmap)).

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

| Field                       | v1.1 (3 runs)      | v2 (3 runs)        | v3 (3 runs)        |
| --------------------------- | ------------------ | ------------------ | ------------------ |
| parties                     | 0.95 [0.95 – 0.95] | 0.98 [0.98 – 0.98] | 0.97 [0.97 – 0.97] |
| agreement_date              | 0.89 [0.84 – 0.93] | 1.00 [1.00 – 1.00] | 0.97 [0.97 – 0.97] |
| effective_date              | 0.93 [0.89 – 0.96] | 0.92 [0.89 – 0.96] | 0.95 [0.92 – 0.96] |
| expiration_date             | 0.76 [0.75 – 0.77] | 0.81 [0.78 – 0.82] | 0.78 [0.75 – 0.83] |
| governing_law               | 0.86 [0.86 – 0.86] | 0.88 [0.86 – 0.91] | 0.88 [0.86 – 0.91] |
| termination_for_convenience | 0.78 [0.78 – 0.78] | 0.86 [0.84 – 0.89] | 0.77 [0.74 – 0.82] |
| **micro**                   | **0.89 [0.88 – 0.90]** | **0.93 [0.92 – 0.94]** | **0.92 [0.91 – 0.92]** |

v1.1 = baseline prompt (v1) with the schema fix (`const` → `enum`); v2 = precise field definitions from error analysis; v3 = v2 plus three rules for consistent v2 errors (see [Prompt v3](#prompt-v3)). **v2 remains the prompt in use.** The very first run (v1, before the schema fix) scored micro F1 0.86 with one schema error.

The [min – max] ranges only show run-to-run noise. The second source of noise is *which* 20 contracts happened to be in dev. A bootstrap over contracts covers that: resample the 20 contracts 2,000 times, pool the 3 runs, and use the same resampled contracts for every version so the differences are paired.

| Micro F1, 95% CI over contracts | Estimate | 95% CI |
| ------------------------------- | -------- | ------ |
| v1.1                            | 0.891    | 0.843 – 0.935 |
| v2                              | 0.932    | 0.893 – 0.965 |
| v3                              | 0.916    | 0.866 – 0.956 |
| **v2 − v1.1** (paired)          | **+0.041** | **+0.018 – +0.067** |
| v3 − v2 (paired)                | −0.016   | −0.045 – +0.010 |

**Reading these numbers honestly:**

- **v2 is a real improvement on dev:** the micro ranges over runs don't overlap (0.88–0.90 vs. 0.92–0.94), and the paired bootstrap over contracts gives +0.041 [+0.018 – +0.067], which excludes 0. Per field the run ranges also don't overlap for `parties`, `agreement_date`, `expiration_date` and `termination_for_convenience`.
- **The confidence intervals of single versions are wide** (about ±0.04 with 20 contracts) and overlap for all three versions. Only the *paired* difference is precise enough to tell versions apart.
- **The `effective_date` "regression" seen after one run each was noise:** over 3 runs the two versions are the same (0.93 vs. 0.92, identical ranges). A single run would have led to the wrong conclusion.
- `governing_law` ranges overlap, so no claim either way.
- An earlier version of the evaluation under-counted correct answers (spelling variants, `England and Wales`). Fixing it raised v1.1 from 0.87 to 0.90 with **no change to the model output**. All numbers above use the same, fixed evaluation.
- **v3 is not better than v2, and it is not clearly worse in micro F1:** the paired difference is −0.016 [−0.045 – +0.010], which includes 0. Per contract-field it shows real damage: two answers that v2 got right in all 3 runs are wrong in all 3 runs in v3, a third is wrong in 2 of 3, and total correct runs fell from 315 to 310 (of 351). No gain plus stable regressions is enough to keep v2.
- v2 was written from dev-set errors, so the dev scores are optimistic. The held-out test set gives the real number.

Cost and speed (v2, one run of 20 contracts): 221k input / 13k output tokens; latency p50 2.2 s, p95 4.7 s. The longer v2 prompt adds ~3% input tokens.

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

**Quote verification on test:** 627 of 653 quotes are verified, 22 near and 4 not found. All 4 are termination clauses that the model shortened with "..." or "[...]". The text is real but abridged, which breaks the copy-character-for-character rule; no evidence was invented.

Known label and conversion issues found on test are logged in `notes/error_analysis.md` and **not fixed**. Fixing them now would be tuning on the test set. The test set is now used up, so no further prompt changes will be scored on it.

## Run-to-run stability as an error signal

For each contract and field, the 3 answers are compared (after the same normalization the evaluation uses). An answer is **unstable** if the runs disagree.

| Prompt | Contract-fields | Unstable | Wrong-run rate, stable | Wrong-run rate, unstable |
| ------ | --------------- | -------- | ---------------------- | ------------------------ |
| v1.1   | 117             | 9        | 13%                    | 48%                      |
| v2     | 117             | 7        | 7%                     | 57%                      |
| v3     | 117             | 7        | 10%                    | 38%                      |

- **High precision:** in v2, 6 of the 7 unstable answers were wrong in at least one run. The seventh was a party name the model spelled `SP ZO.O` in one run and `SP ZO.0` in another; both count as correct.
- **Moderate recall:** instability catches 6 of the 14 contract-fields with any error in v2. The other 8 are wrong **consistently** (same wrong answer 3 times): the suspected label errors, the internal contradiction, and systematic misreadings. Repeated runs can't see those.
- **v3 looks the same:** 6 of its 7 unstable answers have an error, but only 6 of the 17 contract-fields with any error are unstable.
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
| Ambiguous definition                     | 2      | Ending a month-to-month renewal by notice counted as termination for convenience. CUAD itself labels this pattern _no_ in one dev contract and _yes_ in another.                 |
| Contradiction inside the contract        | 1      | Body clause says Florida law; a summary table in the same contract says "Governing Law: State of New York". The model took the table; CUAD took the clause.                    |
| Unstable across runs                     | 1      | Signing date vs. later start date for `effective_date`: three different answers in three runs.                                                                                 |

The suspected label errors are kept in the score. The contradiction case shows a design point for production use: when a document contradicts itself, the system should flag it for human review instead of picking one value. Details and evidence for every case are in [`notes/error_analysis.md`](notes/error_analysis.md).

## Prompt v3

v3 targets only the v2 errors that are **wrong in all 3 runs** and are **not** suspected label errors. Unstable errors are left alone: a rule written for them can't be told apart from luck. v2 has 8 contract-fields with the same wrong answer in all 3 runs. 3 of them pass both checks and each get one general rule; the other 5 are left out. TomOnline is also wrong in all 3 runs, but with different answers, so it counts as unstable and is excluded too.

| Contract-field (v2: correct 0 of 3)  | Decision | Reason |
| ------------------------------------ | -------- | ------ |
| IntlFastFood `governing_law`         | **rule** | The operative clause in the body wins over a summary table; a venue or arbitration place is not governing law. |
| ON2 `expiration_date`                | **rule** | A duration with no named start counts from the effective or agreement date, even when only month and year are known ("April __, 2005" + 18 months → 2006-10). |
| Cerence `effective_date`             | **rule** | If the only statement about effectiveness is "becomes effective when the counterparts are signed and delivered", effective_date is null, even if the contract is "dated as of" a date. No other dev contract has this wording. |
| ATMOS `termination_for_convenience`  | skipped  | CUAD is inconsistent: FTE Networks has the same "month to month after the Initial Term until terminated by 30 days' notice" clause and is labeled _yes_. A rule would move the error from one contract to the other. |
| WPPPLC `expiration_date`             | skipped  | v2 already includes almost the exact sentence as its example of "perpetual", and the model still says null in 3 of 3 runs. More wording would only copy the dev case into the prompt. |
| TomOnline `expiration_date`          | excluded: unstable | Different wrong answers across runs; also a suspected label error (see notes). |
| GLOBALTECH, Usio, SouthernStar       | skipped  | Suspected label errors. |

The schema (`schema.py`) is unchanged, although its `governing_law` description ("US state or country name only") conflicts with the prompt's "list all, separated by '; '". The schema is sent with every prompt, so changing it would make v2 impossible to reproduce and would mix two changes into one comparison.

The success criterion, set before the run: each targeted cell should move from 0 of 3 correct, and no cell that v2 gets right in 3 of 3 runs may get worse. **v3 fails both parts.** (Numbers below use the evaluation after the freeze fix, see [Roadmap](#roadmap).)

**Targeted cells (correct runs out of 3, v2 → v3):**

| Contract-field                 | v2 | v3 | What happened |
| ------------------------------ | -- | -- | ------------- |
| ON2 `expiration_date`          | 0  | 3  | Fixed: 2006-10 from "April __, 2005" + 18 months. |
| Cerence `effective_date`       | 0  | 0  | Rule ignored: the model still copies the "dated as of" date in all 6 runs. |
| IntlFastFood `governing_law`   | 0  | 0  | Rule ignored: the model still takes the summary table. |

**Cells that got worse:**

| Contract-field                         | v2 | v3 | What happened |
| -------------------------------------- | -- | -- | ------------- |
| SouthernStar `agreement_date`          | 3  | 0  | Takes the EDGAR page footer "Source: … SB-2/A, 12/2/2005" as the contract date. The quote exists in the text, so quote verification cannot catch it. |
| Cerence `termination_for_convenience`  | 3  | 0  | Same quote as v2 ("may be terminated by Nuance at any time, in its sole discretion, prior to the Distribution"), now read as false. |
| ArcGroup `expiration_date`             | 3  | 1  | Drops the day in 2 of 3 runs. This is plausibly a side effect of the ON2 example, which ends in "day null". |
| INTERSECT `termination_for_convenience`| 1  | 0  | The conditional-termination error, unstable in v2, is now consistent. |
| FTE / Usio `termination_for_convenience` | 3 | 2 | One run wrong each. |

Two cells moved where the label itself is in doubt, so neither counts as a gain or a loss. IGENE `expiration_date` is now "perpetual" in 3 of 3 runs, which is the reading the notes argue for. ATMOS `termination_for_convenience` went from 0 to 2 of 3 while FTE went from 3 to 2 of 3, and CUAD labels that pair inconsistently.

**Lessons:**
- The text for `agreement_date` and `termination_for_convenience` is identical in v2 and v3, yet both fields shifted. Rules added for one field changed answers on other fields and other contracts, so a prompt change has to be judged on every cell, not only on the cells it targets.
- Two of the three rules were ignored. Like "England, not English" in v2, some instructions don't stick with this model, whatever the wording.
- Quote verification found the project's first `not_found`: in one run the model quoted the table as "State of New **Location:** York", text that does not appear in the contract. The value matches the table, so this is a corrupted quote, not invented evidence. Over 3 runs, 268 of 273 quotes are verified, 4 are near and 1 is not found (v2: 90 of 90).

Writing more dev-specific rules (a v3.1) would deepen the dev overfitting, so v2 stays the prompt for the test-set score.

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
uv run pytest                       # unit tests for the matching and scoring rules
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
- [x] Prompt v3 from the candidates in `notes/error_analysis.md`, only for errors that are stable across runs: tested 3×, no gain over v2 (1 of 3 targets fixed; two cells that v2 got right 3 of 3 times are now wrong 3 of 3 times); v2 remains the prompt
- [x] **Freeze before test:** long country names now match ("Federal Republic of Germany" = "Germany"; long forms taken from labels outside the test split), so one v3 answer flips to correct and v1/v1.1/v2 scores are unchanged; 26 unit tests pin the matching rules (`uv run pytest`); paired bootstrap CIs over contracts in `compare_runs.py`
- [x] Final score on the held-out test set (v2, 3 runs, 50 contracts): **micro F1 0.83 [95% CI 0.73 – 0.92]**; drop from dev concentrated in parties (one 45-party contract) and missed "perpetual"
- [ ] Flag fields for human review using signals that need no labels (run disagreement, quote checks, cross-field checks, metadata quotes, internal contradictions); measure errors caught vs. fields flagged. Note: the test errors have now been read closely, so a flag evaluated on test would be informed by it. Either design on dev and state that caveat, or measure on a fresh set (the 130 unused contracts)
- [ ] (Optional) PDF path on the 20 dev contracts: text vs. sending the PDF to a multimodal model
- [ ] Cleanup: remove `repeat-runs-update/` and the model-comparison leftovers, fix ruff warnings

## License and attribution

CUAD is © The Atticus Project, licensed under CC BY 4.0. Hendrycks et al., _CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review_, NeurIPS 2021.