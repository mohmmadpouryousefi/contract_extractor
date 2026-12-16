"""Score one run against the gold labels.

Usage (from the project root):
    uv run python scripts/evaluate.py --run gemini-3.5-flash-lite__v2 --split dev
"""

import argparse
from pathlib import Path

import pandas as pd

from contract_extractor.evaluate import evaluate_run, load_gold, summarize


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, help="folder name inside data/runs/")
    parser.add_argument("--split", default="dev", choices=["dev", "test", "unused"])
    args = parser.parse_args()

    run_dir = Path("data/runs") / args.run
    records = load_gold(args.split)
    rows, statuses, metas = evaluate_run(run_dir, records)
    summary, micro = summarize(rows)

    print(f"\n=== {args.run} on {args.split} ({len(records)} contracts) ===")
    print("status:", pd.Series(statuses).value_counts().to_dict())
    print(summary.round(2).to_string())
    print(f"\nmicro precision={micro['precision']:.2f}  recall={micro['recall']:.2f}  f1={micro['f1']:.2f}")
    print("(parties are counted per party; other fields per document)")

    if metas:
        m = pd.DataFrame(metas)
        print(f"\nlatency  mean={m.latency_s.mean():.2f}s  p50={m.latency_s.median():.2f}s  p95={m.latency_s.quantile(0.95):.2f}s")
        print(f"tokens   input={m.input_tokens.sum():,}  output={m.output_tokens.sum():,}  thinking={m.thinking_tokens.sum():,}")

    # ---- every non-correct case, for error analysis ----
    errors_path = run_dir / f"errors_{args.split}.csv"
    rows[rows.outcome != "correct"].to_csv(errors_path, index=False)
    print(f"\nerror cases -> {errors_path}")


if __name__ == "__main__":
    main()
