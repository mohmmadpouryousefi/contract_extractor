"""Extract the six fields from one contract and print the JSON (every value with its supporting quote).

Usage (needs GEMINI_API_KEY in .env; one API call, about $0.005 for a typical contract):
    uv run python scripts/extract_one.py path/to/contract.txt
    uv run python scripts/extract_one.py contract.txt --model gemini-3.5-flash-lite --prompt v2 > out.json

The JSON goes to stdout; tokens, latency and the quote check go to stderr, so the output can be piped or saved.
"""

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors
from pydantic import ValidationError

from contract_extractor.extract import extract
from contract_extractor.pricing import cost_usd
from contract_extractor.prompts import LATEST, PROMPTS
from contract_extractor.verify import check_quote, normalize


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("contract", type=Path, help="plain-text contract (.txt)")
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    parser.add_argument("--prompt", default=LATEST, choices=sorted(PROMPTS), help="prompt version")
    args = parser.parse_args()

    text = args.contract.read_text(encoding="utf-8", errors="ignore")
    load_dotenv()
    try:
        extraction, meta = extract(genai.Client(), args.model, text, args.prompt)
    except ValidationError as e:
        sys.exit(f"the model's JSON did not pass the schema:\n{e}")
    except errors.APIError as e:
        sys.exit(f"API error {e.code}: {e.message}")

    result = extraction.model_dump()
    print(json.dumps(result, indent=2, ensure_ascii=False))

    contract_norm = normalize(text)
    quotes = [item["quote"] for item in result.values() if item and item.get("quote")]
    verified = sum(check_quote(q, contract_norm)[0] == "verified" for q in quotes)
    cost = cost_usd(meta)
    print(f"\n{args.model} / prompt {args.prompt}: {meta['latency_s']}s, "
          f"{meta['input_tokens']} input + {meta['output_tokens']} output tokens"
          + (f", ${cost:.4f}" if cost is not None else "")
          + f"; {verified} of {len(quotes)} quotes found verbatim in the contract", file=sys.stderr)


if __name__ == "__main__":
    main()
