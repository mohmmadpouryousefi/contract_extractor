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
## Prompt v3: which v2 errors were targeted

Rule from the roadmap: only errors that are wrong in all 3 v2 runs, and only if they are not suspected label errors. v2 has 8 such contract-fields (stability_dev.csv, pattern "always wrong").

| Contract-field                     | v2 answer (3/3)                      | Decision | Why |
| ---------------------------------- | ------------------------------------ | -------- | --- |
| IntlFastFood governing_law         | "State of New York, U.S.A." (table)  | rule     | Operative body clause beats summary table/schedule; venue/arbitration ≠ governing law. |
| ON2 expiration_date                | null                                 | rule     | Agreement "April __, 2005", term "eighteen (18) months", no start named → count from effective/agreement date → 2006-10 (matches CUAD 10/[]/2006). Worked example added. |
| Cerence effective_date             | 2019-09-30 ("dated as of")           | rule     | CUAD's evidence is the counterparts clause ("shall become effective when … signed … and delivered") → null. Checked all 20 dev texts: only Cerence has this wording, so the rule can't break another dev label. |
| ATMOS termination_for_convenience  | true                                 | skip     | **CUAD is inconsistent.** ATMOS: "Thereafter, this Agreement shall be effective month to month, until terminated by Transporter or Shipper upon … written notice" → labeled No. FTENETWORKS: "After the Initial Term, this Agreement shall continue on a month to month basis until terminated by either party upon thirty (30) days prior written notice" → labeled Yes. Same pattern, opposite labels; a rule would only swap which one is wrong. |
| WPPPLC expiration_date             | null                                 | skip     | v2 already has "may be terminated by either party giving 12 months' notice" as the example of "perpetual", nearly the contract's exact sentence. The model ignores it 3/3. Category: instruction not followed; more wording would just paste the dev case into the prompt. |
| TomOnline expiration_date          | null, null, 2009-10-12               | excluded | Unstable (wrong 3/3 but with different answers), so not one of the 8; also a suspected label error (below). |
| GLOBALTECH tfc, Usio governing_law, SouthernStar parties | — | skip | Suspected label errors (table above). |

Not changed in v3: the schema.py governing_law description conflict (it's sent with every prompt; changing it would break v2 reproducibility and confound v2 vs v3). Left for a separate, schema-versioned change.

Collateral risks to watch in the v3 runs:
- "Venue is not governing law" could push contracts that only name courts toward null. Usio (gold "Virginia, Texas" from arbitration venues) is already null in v2, so no change is expected there.
- The Cerence rule could make the model drop effective_date for contracts that are "dated as of X" and that CUAD labels effective = X (most dev contracts have effective = agreement date). A broader draft rule ("'dated as of X' alone is not the effective_date") was dropped for that reason; the final rule only covers the counterparts clause. Still check every effective_date cell that v2 gets right 3/3.

### Suspected label error: TomOnline expiration_date

- Contract 6.1: "The term of this Agreement shall continue for a period of five years following the initial date of execution of the Memorandum". Recital A: "Memorandum of Terms dated October 12, 2004".
- Five years from the Memorandum → 2009-10-12 (v2 run 3 and some v1.1 runs gave exactly this).
- CUAD: 8/22/10, i.e. five years from this agreement's date (22 Aug 2005), not from the Memorandum.
- Not relabeled. The README error table (first v2 run) still counts it under date arithmetic: run 1 returned null, which is wrong under either reading.

## Prompt v3 results (3 runs, dev)

Correct runs out of 3, v2 → v3, for every contract-field that changed:

| Contract-field                      | v2 | v3 | Note |
| ----------------------------------- | -- | -- | ---- |
| ON2 expiration_date                 | 0  | 3  | **Target, fixed.** |
| Cerence effective_date              | 0  | 0  | Target, rule ignored (still quotes "dated as of September 30, 2019"). |
| IntlFastFood governing_law          | 0  | 0  | Target, rule ignored (still the summary table). |
| SouthernStar agreement_date         | 3  | 0  | Regression. Quote "Source: SOUTHERN STAR ENERGY INC., SB-2/A, 12/2/2005" is the EDGAR page footer, i.e. filing metadata. Verified quote, so quote checking can't catch it. |
| Cerence termination_for_convenience | 3  | 0  | Regression. Same quote as v2, now read as false; TFC text identical in v2 and v3. |
| ArcGroup expiration_date            | 3  | 1  | Regression: day dropped (2023-02-null). Plausibly from the ON2 example ending in "day null". |
| INTERSECT termination_for_convenience | 1 | 0 | Unstable in v2, now consistently wrong (conditional termination read as TFC). |
| FTENETWORKS termination_for_convenience | 3 | 2 | One run false. Label pair with ATMOS is inconsistent in CUAD. |
| Usio termination_for_convenience    | 3  | 2  | One run true. |
| SouthernStar governing_law          | 3  | 3  | One run said "Federal Republic of Germany", first scored as wrong. **Evaluator miss**, fixed in the pre-test freeze (COUNTRY_ALIASES), after which all runs were re-scored: only this answer changed. |
| ATMOS termination_for_convenience   | 0  | 2  | Not targeted; label-inconsistent pair with FTE → neither gain nor loss. |
| ATMOS expiration_date               | 2  | 3  | |
| WPPPLC effective_date               | 1  | 2  | Unstable in both. |
| IGENE expiration_date               | 1  | 0  | Now "perpetual" 3/3, the reading argued for in the label-error table → not a real loss. |

Takeaways:
- Rules leak: agreement_date and termination_for_convenience text is identical in v2 and v3, yet both fields regressed on contracts the new rules don't mention.
- 2 of 3 rules ignored, like "England, not English" in v2.
- First quote `not_found` (v3 r1, IntlFastFood): "Governing Law: State of New Location: York, U.S.A."; line 829 of the contract has no "Location:". Value matches the table → corrupted quote, not fabricated evidence. v3 totals: 268 verified, 4 near, 1 not_found of 273.
- v3 stability (after the freeze re-score): 7 unstable cells, 6 with errors; 6 of 17 error cells unstable; wrong-run rate 10% stable / 38% unstable.
- Decision: v3 rejected (paired bootstrap v3 − v2 = −0.016 [−0.045, +0.010]: no gain), v2 stays `LATEST`. No v3.1: more dev-specific rules would overfit dev further.

## Held-out test (v2, 3 runs): error categories

Evaluation frozen before the run (commit 21fdac4). Everything below is logged only. Nothing in gold.py, evaluate.py or the labels was changed after seeing test.

**parties (F1 0.76, run 1: 113 TP / 27 FP / 42 FN)**
- TELEGLOBE (construction and maintenance agreement among telecom carriers): 45 gold parties = 29% of all test gold parties. The model returned 26 entries using the defined short names as `name` (alias empty): "Advantel" for "Advantage Telecommunications Ltd.", "C&W", "JT", "KT", "China Unicom" … → 13 TP, 13 FP, 32 FN. Model error (the name should be the full legal name), and it dominates the parties score and the CI width.
- GULFSOUTH (affiliate letter agreement): the model lists 10 individuals plus 2 companies. The individuals sign as "the undersigned" shareholders, so they are arguably the real parties; CUAD lists the merger companies (GSMS, PSS, PSS Merger Corp). **Disputed label**, 10 FP.
- Label-parsing artifacts (`parse_parties`), 3–4 FN per run: ABILITY "Each of the foregoing parties is referred to herein as a "Party"…", a combined entry "TELCOSTAR PTE, LTD. and Ability Computer & Software Industries Ltd", and "[ * * * ]" (redacted name, normalizes to an empty string so it can never match); HEALTHGATE "together, Blackwell and Munksgaard shall be referred to as "the Publishers")".

**expiration_date (F1 0.64, run 1: 15 FN, 4 FP)**
- 9 of 15 FN: CUAD "perpetual", model null (CreditCards, AmericanPhysicians, Aimmune, Eton, PalmerSquare, EnergyXXI, Scansource, SeparateAccountII, Tuniu). Same pattern as WPPPLC on dev, where v2 has the exact instruction and the model ignores it → **systematic, confirmed on held-out data**.
- **Gold conversion bug, two-digit years:** gold.py's rule "≤ 30 → 20xx, else 19xx" fails for dates after 2030. Gpaq raw `12/31/34` → gold 1934, contract says "shall terminate on December 31, 2034"; the model's 2034-12-31 is right but scored wrong. RGC raw `1/1/36` → 1936 (20 years from 1 Jan 2016); the model's 2035-12-31 would stay wrong even with the right century. So the rule costs 1 TP per run on test (none on dev).
- Remaining: 4 dates missed (Securian, Middlebrook, Penntex, TELEGLOBE), 2 extra dates.

**Quotes:** 4 not_found of 653 (3 runs), all termination_for_convenience, all with "..." / "[...]" inserted: abridged real text, not invented. 22 near.

**Instability (pre-registered measurement):** 17 unstable of 296 cells, 17 with an error (precision 100%); 17 of 51 error cells caught (recall 33%). Wrong-run rate 12% stable / 57% unstable.

**Contamination note for the review-flag step:** these test errors have now been read closely (short name used as name, extra signers, abridged quotes, missed perpetual). Any flag designed after this is informed by test, so a test measurement of it is no longer clean. Either design on dev only and state the caveat, or evaluate on a fresh set (the 130 unused contracts).
