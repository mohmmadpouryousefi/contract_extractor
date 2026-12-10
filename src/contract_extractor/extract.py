import time

from google import genai

from contract_extractor.schema import ContractExtraction

PROMPT_VERSION = "v2"

SYSTEM_PROMPT = """You are a careful legal analyst. Extract information from the commercial contract the user provides.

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


def extract(client: genai.Client, model: str, contract_text: str) -> tuple[ContractExtraction, dict]:
    """Send one contract to the model and return the parsed extraction plus usage/latency metadata."""
    start = time.perf_counter()
    response = client.models.generate_content(
        model=model,
        contents=contract_text,
        config={
            "system_instruction": SYSTEM_PROMPT,
            "response_mime_type": "application/json",
            "response_json_schema": ContractExtraction.model_json_schema(),
        },
    )
    latency = time.perf_counter() - start

    usage = response.usage_metadata
    meta = {
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "latency_s": round(latency, 2),
        "input_tokens": usage.prompt_token_count,
        "output_tokens": usage.candidates_token_count,
        "thinking_tokens": usage.thoughts_token_count or 0,
    }
    # Raises pydantic.ValidationError if the JSON breaks our schema (e.g. month = 13)
    return ContractExtraction.model_validate_json(response.text), meta