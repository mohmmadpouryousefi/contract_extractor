"""Score one run against the gold labels.

Usage (from the project root):
    uv run python scripts/evaluate.py --run gemini-3.5-flash-lite__v1 --split dev
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from contract_extractor.evaluate import FIELDS, outcome, score_field
from contract_extractor.gold import clean_alias

GOLD_PATH = Path("data/processed/gold.jsonl")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, help="folder name inside data/runs/")
    parser.add_argument("--split", default="dev", choices=["dev", "test"])
    args = parser.parse_args()

    run_dir = Path("data/runs") / args.run
    records = [json.loads(line) for line in GOLD_PATH.read_text(encoding="utf-8").splitlines()]
    records = [r for r in records if r["split"] == args.split]

    rows, metas, statuses = [], [], []
    for rec in records:
        path = run_dir / f"{rec['doc_id']}.json"
        result = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"status": "missing"}
        statuses.append(result["status"])
        extraction = result.get("extraction") or {}  # failed docs: everything counts as "not predicted"
        if result["status"] == "ok":
            metas.append(result["meta"])

        for field in FIELDS:
            if field in rec["skip_fields"]:
                continue
            gold = rec["gold"][field]
            pred = (extraction.get(field) or {}).get("value")
            if field == "parties" and pred:
                pred = [{**p, "alias": clean_alias(p.get("alias"))} for p in pred]
            counts = score_field(field, gold, pred)
            rows.append({"doc_id": rec["doc_id"], "field": field, **counts,
                         "outcome": outcome(counts), "gold": json.dumps(gold), "pred": json.dumps(pred)})

    df = pd.DataFrame(rows)

    # ---- per-field precision / recall ----
    summary = df.groupby("field")[["tp", "fp", "fn", "tn"]].sum().reindex(FIELDS)
    summary["precision"] = summary.tp / (summary.tp + summary.fp)
    summary["recall"] = summary.tp / (summary.tp + summary.fn)
    summary["f1"] = 2 * summary.precision * summary.recall / (summary.precision + summary.recall)
    total = summary[["tp", "fp", "fn"]].sum()
    micro_p = total.tp / (total.tp + total.fp)
    micro_r = total.tp / (total.tp + total.fn)

    print(f"\n=== {args.run} on {args.split} ({len(records)} contracts) ===")
    print("status:", pd.Series(statuses).value_counts().to_dict())
    print(summary.round(2).to_string())
    print(f"\nmicro precision={micro_p:.2f}  recall={micro_r:.2f}  f1={2 * micro_p * micro_r / (micro_p + micro_r):.2f}")
    print("(parties are counted per party; other fields per document)")

    if metas:
        m = pd.DataFrame(metas)
        print(f"\nlatency  mean={m.latency_s.mean():.2f}s  p50={m.latency_s.median():.2f}s  p95={m.latency_s.quantile(0.95):.2f}s")
        print(f"tokens   input={m.input_tokens.sum():,}  output={m.output_tokens.sum():,}  thinking={m.thinking_tokens.sum():,}")

    # ---- every non-correct case, for error analysis ----
    errors_path = run_dir / f"errors_{args.split}.csv"
    df[df.outcome != "correct"].to_csv(errors_path, index=False)
    print(f"\nerror cases -> {errors_path}")


if __name__ == "__main__":
    main()