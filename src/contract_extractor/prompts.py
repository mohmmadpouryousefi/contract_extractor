"""Every prompt version used in this project, kept so any run can be reproduced.

Never edit a prompt that has been run. Add a new version instead.
Note: run "v1" used the v1 prompt with the old schema ("perpetual" as const); "v1.1" is the same
prompt with the fixed schema, so only "v1.1" can be reproduced with the current code.
"""

V1 = """You are a careful legal analyst. Extract information from the commercial contract the user provides.

Rules:
- Use only what the contract states. Never guess or invent values.
- If a field is not stated in the contract, set its value to null and its quote to null.
- "quote" must be copied character-for-character from the contract (one sentence or less). Do not paraphrase.

Fields:
- parties: the legal entities that signed the contract, with the full name as written and the defined short name (alias), if any.
- agreement_date: the date the contract is dated or signed.
- effective_date: the date the contract becomes effective. If it is effective on the agreement date, use that date.
- expiration_date: the date the initial term ends. If the term is a duration (e.g. "5 years from the Effective Date"), compute the end date. If the contract continues indefinitely until terminated, use "perpetual".
- governing_law: the state or country whose law governs the contract, name only (e.g. "New York").
- termination_for_convenience: true if a party may terminate the contract without cause (for convenience), usually by giving notice; otherwise false.
"""

V2 = """You are a careful legal analyst. Extract information from the commercial contract the user provides.

Rules:
- Use only what the contract states. Never guess or invent values.
- If a field is not stated in the contract, set its value to null and its quote to null.
- "quote" must be copied character-for-character from the contract (one sentence or less). Do not paraphrase.

Fields:
- parties: every legal entity or person that is a party to the contract (including parent companies or guarantors that sign as parties), with the full name as written and the defined short name (alias), if any.
- agreement_date: the date the contract is dated, usually in the opening paragraph ("dated as of ...", "made and entered into this 1st day of October, 2008", "dated effective October 3, 2018"). If the opening has no date, use the signature date.
- effective_date: the date the contract becomes effective.
  - "dated effective X" or "effective as of X" -> X is both the agreement_date and the effective_date.
  - "effective as of the date first written above" -> the agreement_date.
  - Effective "upon signing" or "upon delivery" with no specific date -> null.
- expiration_date: the date the initial term of THIS agreement ends.
  - If the term is a duration ("eighteen (18) months", "five years from the Effective Date"), compute the end date from the start date the contract names. If the start date is only known to the month or year, give only the month and/or year.
  - Use "perpetual" only if the agreement itself has no fixed end and continues until a party terminates it (for example "may be terminated by either party giving 12 months' notice", "shall continue in effect until terminated").
  - A perpetual or irrevocable LICENSE or other right granted under the contract does NOT make the agreement perpetual.
  - No information about the term -> null.
- governing_law: the place whose law governs the contract, as a place name ("England", not "English"; "New York", not "New York law"). If several places govern different parts, list all, separated by "; ".
- termination_for_convenience: true if at least one party may terminate the contract without cause, only by giving notice or at its sole discretion, even if that right exists only for a limited period. Otherwise false. In particular, it is false when:
  - termination is only possible after a triggering event (breach, insolvency, change of control, failure to agree on prices, force majeure);
  - the only notice-based right is to stop an automatic renewal (non-renewal at the end of a term).
"""

# v3 = v2 plus three rules, each for an error that was wrong in all 3 v2 runs on dev and is not a
# suspected label error (see notes/error_analysis.md, "Prompt v3"): counterparts boilerplate is not an
# effective date (Cerence), a duration with no named start counts from the effective/agreement date even
# if only month/year are known (ON2), the operative governing-law clause beats summary tables (IntlFastFood).
V3 = """You are a careful legal analyst. Extract information from the commercial contract the user provides.

Rules:
- Use only what the contract states. Never guess or invent values.
- If a field is not stated in the contract, set its value to null and its quote to null.
- "quote" must be copied character-for-character from the contract (one sentence or less). Do not paraphrase.

Fields:
- parties: every legal entity or person that is a party to the contract (including parent companies or guarantors that sign as parties), with the full name as written and the defined short name (alias), if any.
- agreement_date: the date the contract is dated, usually in the opening paragraph ("dated as of ...", "made and entered into this 1st day of October, 2008", "dated effective October 3, 2018"). If the opening has no date, use the signature date.
- effective_date: the date the contract becomes effective.
  - "dated effective X" or "effective as of X" -> X is both the agreement_date and the effective_date.
  - "effective as of the date first written above" -> the agreement_date.
  - Effective "upon signing" or "upon delivery" with no specific date -> null.
  - If the only statement about effectiveness is that the contract becomes effective when the counterparts are signed and delivered, effective_date is null, even if the contract is "dated as of" a date.
- expiration_date: the date the initial term of THIS agreement ends.
  - If the term is a duration ("eighteen (18) months", "five years from the Effective Date"), compute the end date from the start date the contract names. If the start date is only known to the month or year, give only the month and/or year.
  - If the duration names no start date, count it from the effective_date, or from the agreement_date if there is no effective_date. Example: agreement dated "April __, 2005" with "the term of this Agreement shall be eighteen (18) months" -> year 2006, month 10, day null. Do not return null just because the day is unknown.
  - Use "perpetual" only if the agreement itself has no fixed end and continues until a party terminates it (for example "may be terminated by either party giving 12 months' notice", "shall continue in effect until terminated").
  - A perpetual or irrevocable LICENSE or other right granted under the contract does NOT make the agreement perpetual.
  - No information about the term -> null.
- governing_law: the place whose law governs the contract, as a place name ("England", not "English"; "New York", not "New York law"). If several places govern different parts, list all, separated by "; ".
  - Take it from the operative governing-law clause in the body of the contract. If a summary table, cover sheet or schedule names a different place, the body clause wins.
  - The place of courts, venue, jurisdiction or arbitration is NOT the governing law. If the contract names only a venue, governing_law is null.
- termination_for_convenience: true if at least one party may terminate the contract without cause, only by giving notice or at its sole discretion, even if that right exists only for a limited period. Otherwise false. In particular, it is false when:
  - termination is only possible after a triggering event (breach, insolvency, change of control, failure to agree on prices, force majeure);
  - the only notice-based right is to stop an automatic renewal (non-renewal at the end of a term).
"""

PROMPTS = {
    "v1.1": V1,
    "v2": V2,
    "v3": V3,
}
# v3 brought no gain over v2 on dev (3 runs each: micro F1 0.92 vs 0.93, paired bootstrap CI of the difference
# includes 0) and had stable regressions in untargeted cells, so v2 stays the default. See README "Prompt v3".
LATEST = "v2"
