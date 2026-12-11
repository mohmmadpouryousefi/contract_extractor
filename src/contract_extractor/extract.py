import time

from google import genai

from contract_extractor.prompts import PROMPTS
from contract_extractor.schema import ContractExtraction


def extract(client: genai.Client, model: str, contract_text: str, prompt_version: str) -> tuple[ContractExtraction, dict]:
    """Send one contract to the model and return the parsed extraction plus usage/latency metadata."""
    start = time.perf_counter()
    response = client.models.generate_content(
        model=model,
        contents=contract_text,
        config={
            "system_instruction": PROMPTS[prompt_version],
            "response_mime_type": "application/json",
            "response_json_schema": ContractExtraction.model_json_schema(),
        },
    )
    latency = time.perf_counter() - start

    usage = response.usage_metadata
    meta = {
        "model": model,
        "prompt_version": prompt_version,
        "latency_s": round(latency, 2),
        "input_tokens": usage.prompt_token_count,
        "output_tokens": usage.candidates_token_count,
        "thinking_tokens": usage.thoughts_token_count or 0,
    }
    # Raises pydantic.ValidationError if the JSON breaks our schema (e.g. month = 13)
    return ContractExtraction.model_validate_json(response.text), meta
