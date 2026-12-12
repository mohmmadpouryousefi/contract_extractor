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


## v2 vs v3 (3 runs each, dev)

| Field | F1 v2 mean [min–max] | F1 v3 mean [min–max] | Change |
|---|---|---|---|
| Parties | 0.98 [0.98–0.98] | 0.97 [0.97–0.97] | ⬇ small |
| Agreement Date | 1.00 [1.00–1.00] | 0.97 [0.97–0.97] | ⬇ SouthernStar: EDGAR footer date taken as agreement date (3/3) |
| Effective Date | 0.92 [0.89–0.96] | 0.95 [0.92–0.96] | ≈ (WPPPLC 1/3 → 2/3, noise range) |
| Expiration Date | 0.81 [0.78–0.82] | 0.78 [0.75–0.83] | ≈ ON2 fixed 3/3, ArcGroup loses the day 2/3, IGENE "perpetual" 3/3 (label-suspect) |
| Governing Law | 0.88 [0.86–0.91] | 0.88 [0.86–0.91] | = IntlFastFood still wrong 3/3 (v3 was 0.86 [0.80–0.91] before the country-name fix) |
| Termination For Convenience | 0.86 [0.84–0.89] | 0.77 [0.74–0.82] | ⬇ Cerence 3/3 → 0/3 with unchanged TFC text |
| micro F1 | 0.93 [0.92–0.94] | 0.92 [0.91–0.92] | ≈ correct runs 315 → 310 of 351; paired bootstrap v3 − v2 = −0.016 [−0.045, +0.010] |
| Input tokens / run | 221K | 225K | +2% |
| Latency p50 / p95 | 2.2 s / 4.7 s | 1.9 s / 2.7 s | |

Verdict: v3 rejected (no gain, stable regressions), `LATEST` stays `v2`. Numbers re-scored after the pre-test freeze (country-name fix).

## Held-out test (v2, 3 runs, 50 contracts) — final score

| Field | Dev v2 | Test v2 |
|---|---|---|
| Parties | 0.98 [0.98–0.98] | 0.76 [0.76–0.77] |
| Agreement Date | 1.00 [1.00–1.00] | 0.96 [0.95–0.98] |
| Effective Date | 0.92 [0.89–0.96] | 0.91 [0.90–0.91] |
| Expiration Date | 0.81 [0.78–0.82] | 0.64 [0.64–0.64] |
| Governing Law | 0.88 [0.86–0.91] | 0.96 [0.96–0.96] |
| Termination For Convenience | 0.86 [0.84–0.89] | 0.85 [0.84–0.87] |
| micro F1 | 0.93 [0.92–0.94] | **0.83 [0.83–0.83]**, bootstrap 95% CI [0.730, 0.917] |
| Status | 60/60 ok | 150/150 ok |
| Tokens / run | 221K in / 13K out | 534K in / 29K out (~$0.23) |
| Latency p50 / p95 | 2.2 s / 4.7 s | 1.9 s / 2.6–3.0 s |

Sensitivity (not the score): without TELEGLOBE (45 of 155 gold parties) micro F1 0.887; without the parties field 0.883.
