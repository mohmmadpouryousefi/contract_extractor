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
Other WPPPLC errors, stable across all runs: governing_law "English" vs. gold "England" (deliberately not accepted), expiration_date "perpetual" missed.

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

## v3 candidates

- schema.py governing_law description contradicts prompt v2 ("US state or country name only" vs. "list all, separated by '; '").
- effective_date: later specific start date of term/services/appointment = effective_date (WPP). Only worth adding if the repeated runs above show v2 is consistently wrong on WPPPLC.
- governing_law: prefer the operative clause in the body over summary tables/schedules; litigation venue ≠ governing law.