## v1.1 vs v2 comparison

| Field | F1 (v1.1) | F1 (v2) | Change | Likely cause |
|---|---|---|---|---|
| Parties | 0.95 | 0.98 | ⬆ | Rule: "the parent company and the guarantor are also parties to the contract" |
| Agreement Date | 0.93 | 1.00 | ⬆ | Patterns "this 1st day of" and "dated effective" |
| Effective Date | 0.96 | 0.89 | ⬇ | ⚠️ Regression, needs investigation |
| Expiration Date | 0.75 | 0.82 | ⬆ | FP dropped from 3 to 1 (likely the "perpetual license ≠ perpetual agreement" rule). FN still 3 |
| Governing Law | 0.86 | 0.86 | = | IntlFastFood (possible hallucination) still present |
| Termination For Convenience | 0.78 | 0.89 | ⬆ | Recall is now perfect; FP dropped from 3 to 2 |
| micro F1 | 0.90 | 0.93 | ⬆ | |
| Cost | 214K input tokens | 221K | +3% | Longer prompt |
| p95 latency | 5.05s | 4.70s | ≈ | |
## v3 candidates
- schema.py governing_law description contradicts prompt v2 ("US state or country name only" vs. "list all, separated by '; '").
- effective_date: later specific start date of term/services/appointment = effective_date (WPP).