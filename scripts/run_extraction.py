"""Run extraction on one split and save one JSON result per contract.

Usage (from the project root):
    uv run python scripts/run_extraction.py --model MODEL_NAME --split dev --limit 3
    uv run python scripts/run_extraction.py --model MODEL_NAME --prompt v1.1 --repeat 3

Repeat r is saved in data/runs/<model>__<prompt>/ for r = 1 and in .../<model>__<prompt>__r<r>/ after that,
so an existing single run counts as repeat 1.
"""

import argparse
import importlib
import json
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors
from pydantic import ValidationError

from contract_extractor.evaluate import load_gold
from contract_extractor.extract import extract
from contract_extractor.prompts import LATEST, PROMPTS

RETRY_CODES = (429, 500, 502, 503, 504)


def transport_errors() -> tuple[type[Exception], ...]:
    """Timeout and connection errors of the SDK's HTTP library. google-genai uses httpx2 when it is installed
    and httpx otherwise; the two have separate exception classes, and the SDK doesn't retry them by default."""
    classes = []
    for name in ("httpx2", "httpx"):
        try:
            classes.append(importlib.import_module(name).TransportError)
        except (ImportError, AttributeError):
            pass
    return tuple(classes)


TRANSPORT_ERRORS = transport_errors()


def run_dir_for(model: str, prompt: str, repeat: int) -> Path:
    name = f"{model}__{prompt}" + ("" if repeat == 1 else f"__r{repeat}")
    return Path("data/runs") / name


def run_once(client: genai.Client, model: str, prompt: str, records: list[dict], run_dir: Path, sleep: float) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n{len(records)} contracts -> {run_dir}")

    for i, rec in enumerate(records, 1):
        out_path = run_dir / f"{rec['doc_id']}.json"
        if out_path.exists():
            cached = json.loads(out_path.read_text(encoding="utf-8"))
            if cached["status"] != "api_error":
                print(f"[{i}] skip (cached) {rec['doc_id'][:60]}")
                continue

        text = Path(rec["txt_path"]).read_text(encoding="utf-8", errors="ignore")
        result = {"doc_id": rec["doc_id"]}

        waits = [10, 30, 60]  # seconds to wait before each retry
        for attempt in range(len(waits) + 1):
            try:
                extraction, meta = extract(client, model, text, prompt)
                result |= {"status": "ok", "extraction": extraction.model_dump(), "meta": meta}
                break
            except ValidationError as e:
                result |= {"status": "schema_error", "error": str(e)}
                break
            except errors.APIError as e:
                if e.code in RETRY_CODES and attempt < len(waits):
                    print(f"[{i}] {e.code}, retry in {waits[attempt]}s ...")
                    time.sleep(waits[attempt])
                    continue
                result |= {"status": "api_error", "error": f"{e.code} {e.message}"}
                break
            except TRANSPORT_ERRORS as e:  # timeout or dropped connection; saved as api_error, so a re-run retries it
                if attempt < len(waits):
                    print(f"[{i}] {type(e).__name__}, retry in {waits[attempt]}s ...")
                    time.sleep(waits[attempt])
                    continue
                result |= {"status": "api_error", "error": f"{type(e).__name__}: {e}"}
                break

        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        meta = result.get("meta", {})
        print(f"[{i}] {result['status']:12} {meta.get('latency_s', '-')}s "
              f"in={meta.get('input_tokens', '-')} out={meta.get('output_tokens', '-')}  {rec['doc_id'][:50]}")
        time.sleep(sleep)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--prompt", default=LATEST, choices=sorted(PROMPTS), help="prompt version")
    parser.add_argument("--split", default="dev", choices=["dev", "test", "unused"])
    parser.add_argument("--repeat", type=int, default=1, help="number of independent runs")
    parser.add_argument("--limit", type=int, default=None, help="only the first N contracts")
    parser.add_argument("--sleep", type=float, default=6.0, help="seconds between requests (free-tier rate limit)")
    args = parser.parse_args()

    load_dotenv()
    client = genai.Client()  # reads GEMINI_API_KEY from the environment
    records = load_gold(args.split)[: args.limit]

    for r in range(1, args.repeat + 1):
        run_once(client, args.model, args.prompt, records, run_dir_for(args.model, args.prompt, r), args.sleep)


if __name__ == "__main__":
    main()
