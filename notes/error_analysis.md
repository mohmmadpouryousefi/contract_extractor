## Termination For Convenience

- GLOBALTECHNOLOGIESLTD: model=True, CUAD=No, clause empty.
  "Either Party shall have the right to terminate this Agreement with notice" → likely CUAD label error. Not relabeled.
- ATMOSENERGYCORP: model=True, CUAD=No. Month-to-month evergreen ended by notice.
  CUAD treats this as renewal termination, not TFC → rule added in prompt v2, still predicted True in v2.

## Agreement Date

- Zounds: "dated effective October 3, 2018" → model only set effective_date; CUAD uses it for both → fixed in prompt v2.

## Suspected CUAD label errors (logged, not relabeled)

Checked against the contract text. Gold labels stay as they are, so these still count against the model where they cost points.

| Contract              | Field                       | CUAD label                                           | Model (v2)     | Evidence in the contract                                                                                                                                                                                                                                         |
| --------------------- | --------------------------- | ---------------------------------------------------- | -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GLOBALTECHNOLOGIESLTD | termination_for_convenience | No                                                   | True           | "Either Party shall have the right to terminate this Agreement with notice, and the effective date of termination shall be the date such notice is received" (see above)                                                                                         |
| IGENEBIOTECHNOLOGY    | expiration_date             | empty                                                | perpetual      | "The Parties envision the Joint Venture continuing in effect for an indefinite period, subject to termination in accordance with this Agreement." No fixed term anywhere. Debatable: the sentence is about the joint venture, not the agreement itself.          |
| UsioInc               | governing_law               | Virginia, Texas                                      | null           | No governing-law clause. The only Virginia/Texas mentions are the parties' addresses and two arbitration venues ("arbitration in San Antonio, Texas" / "arbitration in McLean, Virginia"). CUAD seems to have taken the arbitration venues as the governing law. |
| SouthernStarEnergy    | parties                     | Web site owners; Software Publishers; element 5 GmbH | element 5 GmbH | General terms and conditions, not a two-party contract. "Web site owners" and "Software Publishers" are audience groups, not named legal entities.                                                                                                               |
| FTENETWORKS           | parties                     | "FRE Networks"                                       | FTE Networks   | Typo in the label: the contract says "FTE Networks" 3 times and "FRE Networks" 0 times. Costs no points (name matching accepts the spelling difference).                                                                                                         |

## Instability: WPPPLC effective_date

Gold 27 Jan 2020 ("The Appointment will begin on 27 January 2020 …"); the agreement is "made on 1 October 2019".

| Run  | Prompt               | Model value  |
| ---- | -------------------- | ------------ |
| v1   | v1                   | 2019-10-01 ✗ |
| v1.1 | v1 (schema fix only) | 2020-01-27 ✓ |
| v2   | v2                   | 2019-10-01 ✗ |

v1 and v1.1 use the same prompt and still disagree, so this contract flips between runs. The v1.1 → v2 effective_date drop (0.96 → 0.89) is this single contract, so it may be **run-to-run noise rather than a v2 regression**. To tell the two apart, re-run WPPPLC a few times with each prompt before changing the prompt.

**Confirmed by 3 runs per prompt:** v1.1 answers 2020-01-27, 2020-01-27, 2019-10-01; v2 answers 2019-10-01, 2020-01-27, null. effective_date F1 over 3 runs: v1.1 0.93 [0.89–0.96], v2 0.92 [0.89–0.96], identical ranges → the drop was noise, not a regression.
Other WPPPLC errors: governing_law "English" vs. gold "England" (deliberately not accepted; with v2 the model says "England" in 1 of 3 runs), expiration_date "perpetual" missed.

## Internal contradiction — IntlFastFood / governing_law (not a hallucination)

- Body clause 19.3: "laws of the State of Florida" (CUAD label). New York appears there only as litigation venue.
- Summary table (line 829): "Governing Law: State of New York, U.S.A." → model picked this.
- Quote verified (exists in text). Category: conflicting statements within one document.
- v3 candidate: operative body clause takes precedence over summary tables/schedules.
- Production design: flag internal conflicts for human review instead of picking one.

## Quote verification (v2, dev)

- 90/90 extracted values have a quote found in the contract text → no fabricated evidence.
- v2 has 12 field-level errors on dev. All 8 where the model returned a value have verified quotes → these are interpretation errors (right text, wrong reading), not hallucinations. The other 4 are missed values (null), which have no quote to check.
- Quote verification is necessary but not sufficient; need other signals (run-to-run consistency, model disagreement, cross-field checks).

## Repeated runs (3× per prompt, dev)

| Prompt | Micro F1 mean [min–max] | Unstable contract-fields | Wrong-run rate stable / unstable |
| ------ | ----------------------- | ------------------------ | -------------------------------- |
| v1.1   | 0.89 [0.88–0.90]        | 9 of 117                 | 13% / 48%                        |
| v2     | 0.93 [0.92–0.94]        | 7 of 117                 | 7% / 57%                         |

- v2 > v1.1 is real on dev (ranges don't overlap). Per field: parties, agreement_date, expiration_date, termination_for_convenience improved; effective_date and governing_law unchanged within noise.
- Instability as an error flag (v2): 6 of 7 unstable cells had an error (precision 86%), but only 6 of 14 cells with any error were unstable (recall 43%). The 8 missed ones are consistent errors: suspected label errors, the IntlFastFood contradiction, Usio, ON2/TomOnline expiration.
- False alarm: IntlFastFood parties, "SP ZO.O" vs "SP ZO.0" spelling flip; both match gold.
- Lucky fixes in single-run v2: INTERSECT termination_for_convenience correct in 1 of 3 runs only (false, true, true); WPPPLC "England" in 1 of 3.
- TomOnline expiration: wrong in all 6 runs (v1.1 gives 2013-10-12 or 2009-10-12; v2 mostly null) → stable date-arithmetic problem, not noise.
- Intricon agreement_date: v1.1 wrong 3/3 (null or 2008-07-16), v2 correct 3/3 → a real v2 fix.

## v3 candidates

- schema.py governing_law description contradicts prompt v2 ("US state or country name only" vs. "list all, separated by '; '").
- effective_date: later specific start date of term/services/appointment = effective_date (WPP). Repeated runs: v2 is not consistently wrong on WPPPLC but unstable (3 different answers) → a clearer rule may stabilize it; low priority.
- governing_law: prefer the operative clause in the body over summary tables/schedules; litigation venue ≠ governing law.