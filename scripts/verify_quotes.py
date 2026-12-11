"""Verify every quote of one run against the contract text, and relate it to the eval outcome.

Usage (from the project root; run scripts/evaluate.py for the same run first):
    uv run python scripts/verify_quotes.py --run gemini-3.5-flash-lite__v2 --split dev
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from contract_extractor.evaluate import FIELDS
from contract_extractor.verify import check_quote, normalize, value_in_quote

GOLD_PATH = Path("data/processed/gold.jsonl")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--split", default="dev", choices=["dev", "test"])
    args = parser.parse_args()

    run_dir = Path("data/runs") / args.run
    records = [json.loads(line) for line in GOLD_PATH.read_text(encoding="utf-8").splitlines()]
    records = [r for r in records if r["split"] == args.split]

    rows = []
    for rec in records:
        path = run_dir / f"{rec['doc_id']}.json"
        if not path.exists():
            continue
        result = json.loads(path.read_text(encoding="utf-8"))
        if result["status"] != "ok":
            continue
        contract = normalize(Path(rec["txt_path"]).read_text(encoding="utf-8", errors="ignore"))

        for field in FIELDS:
            item = result["extraction"][field]
            value, quote = item["value"], item["quote"]
            if value is None or value is False or value == []:
                continue  # nothing claimed -> nothing to verify
            status, score = check_quote(quote, contract)
            rows.append({
                "doc_id": rec["doc_id"], "field": field, "status": status, "score": score,
                "value_in_quote": value_in_quote(field, value, quote),
                "value": json.dumps(value), "quote": quote,
            })

    df = pd.DataFrame(rows)

    # attach the eval outcome: errors_<split>.csv lists every non-correct case
    errors_path = run_dir / f"errors_{args.split}.csv"
    if errors_path.exists():
        errors = pd.read_csv(errors_path)[["doc_id", "field", "outcome"]]
        df = df.merge(errors, on=["doc_id", "field"], how="left")
        df["outcome"] = df["outcome"].fillna("correct")

    print(f"\n=== quote check: {args.run} on {args.split} ({len(df)} extracted values) ===")
    print(pd.crosstab(df.field, df.status, margins=True).to_string())

    if "outcome" in df:
        print("\neval outcome by quote status:")
        print(pd.crosstab(df.status, df.outcome, margins=True).to_string())

    suspicious = df[(df.status != "verified") | (df.value_in_quote == False)]  # noqa: E712
    print(f"\n{len(suspicious)} suspicious values:")
    for _, r in suspicious.iterrows():
        print(f"[{r.status} {r.score:.0f}] {r.field:28} {r.doc_id[:45]}")
        print(f"     value = {r.value}   value_in_quote = {r.value_in_quote}   outcome = {r.get('outcome', '-')}")
        quote = r.quote if isinstance(r.quote, str) else None
        print(f"     quote = {quote[:160] if quote else None!r}")

    out = run_dir / f"quotes_{args.split}.csv"
    df.to_csv(out, index=False)
    print(f"\nall quote checks -> {out}")


if __name__ == "__main__":
    main()