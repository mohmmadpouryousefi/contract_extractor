"""Compare repeated runs: how much the scores spread, and which answers change between runs.

Usage (from the project root; each name is a base run, its repeats <base>__r2, <base>__r3 ... are found automatically):
    uv run python scripts/compare_runs.py --runs gemini-3.5-flash-lite__v1.1 gemini-3.5-flash-lite__v2 --split dev
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from contract_extractor.evaluate import (
    FIELDS,
    bootstrap_micro_f1,
    canonical,
    evaluate_run,
    load_gold,
    stable,
    summarize,
)

RUNS = Path("data/runs")


def repeat_dirs(base: str) -> list[Path]:
    extra = sorted(RUNS.glob(f"{base}__r*"), key=lambda p: int(p.name.rsplit("__r", 1)[1]))
    return [RUNS / base, *extra]


def analyse(base: str, records: list[dict], split: str) -> dict:
    dirs = repeat_dirs(base)
    f1 = {}
    per_run = []
    for i, d in enumerate(dirs, 1):
        rows, _, _ = evaluate_run(d, records)
        summary, micro = summarize(rows)
        f1[f"r{i}"] = [*summary.f1.tolist(), micro["f1"]]
        rows["run"] = i
        per_run.append(rows)

    scores = pd.DataFrame(f1, index=[*FIELDS, "MICRO"])
    scores["mean"] = scores.mean(axis=1)
    scores["min"] = scores[[c for c in scores if c.startswith("r")]].min(axis=1)
    scores["max"] = scores[[c for c in scores if c.startswith("r")]].max(axis=1)

    print(f"\n================ {base}  ({len(dirs)} runs) ================")
    print("F1 per run:")
    print(scores.round(2).to_string())

    result = {"base": base, "n_runs": len(dirs), "scores": scores, "rows": pd.concat(per_run)}
    if len(dirs) < 2:
        print("only one run - nothing to compare for stability")
        return result

    # ---- stability: does the answer for (contract, field) change between runs? ----
    all_rows = pd.concat(per_run)
    all_rows["answer"] = [canonical(f, json.loads(p)) for f, p in zip(all_rows.field, all_rows.pred)]
    all_rows["correct"] = all_rows.outcome == "correct"
    all_rows["value"] = [json.loads(p) for p in all_rows.pred]
    cells = all_rows.groupby(["doc_id", "field"]).agg(
        n_correct=("correct", "sum"),
        answers=("answer", list),
        values=("value", list),
        gold=("gold", "first"),
    ).reset_index()
    n = len(dirs)
    # pairwise with the scorer's own matching, not "number of distinct strings" (party matching isn't transitive)
    cells["stable"] = [stable(f, v) for f, v in zip(cells.field, cells["values"])]
    cells["pattern"] = cells.n_correct.map(
        lambda k: "always correct" if k == n else ("always wrong" if k == 0 else "sometimes wrong"))

    print("\nstability x correctness (one row = one contract-field):")
    print(pd.crosstab(cells.stable.map({True: "stable", False: "unstable"}), cells.pattern, margins=True).to_string())

    wrong_share = 1 - cells.n_correct / n
    for label, mask in [("stable", cells.stable), ("unstable", ~cells.stable)]:
        if mask.any():
            print(f"  {label:8}: {mask.sum():3} cells, wrong in {wrong_share[mask].mean():.0%} of runs")

    unstable = cells[~cells.stable]
    print(f"\n{len(unstable)} unstable answers:")
    for _, c in unstable.iterrows():
        print(f"  {c.field:28} {c.doc_id[:45]}  correct {c.n_correct}/{n}")
        print(f"      gold    = {c.gold[:100]}")
        for i, a in enumerate(c.answers, 1):
            print(f"      run {i}   = {a[:100]}")

    # "_fixed": pairwise stability (after 6063834). The committed stability_<split>.csv files are the frozen record.
    out = RUNS / base / f"stability_{split}_fixed.csv"
    cells.drop(columns=["answers", "values"]).to_csv(out, index=False)
    print(f"\nstability per contract-field -> {out}")
    result["cells"] = cells
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="+", required=True, help="base run names inside data/runs/")
    parser.add_argument("--split", default="dev", choices=["dev", "test", "unused"])
    parser.add_argument("--bootstrap", type=int, default=2000, help="bootstrap resamples for the CIs")
    args = parser.parse_args()

    records = load_gold(args.split)
    results = [analyse(base, records, args.split) for base in args.runs]

    if len(results) > 1:
        print("\n================ comparison (F1: mean [min - max]) ================")
        table = pd.DataFrame({
            f"{r['base']} ({r['n_runs']}x)": [
                f"{m:.2f} [{lo:.2f}-{hi:.2f}]"
                for m, lo, hi in zip(r["scores"]["mean"], r["scores"]["min"], r["scores"]["max"])
            ]
            for r in results
        }, index=[*FIELDS, "MICRO"])
        print(table.to_string())

    # ---- sampling noise over contracts: which contracts we happened to pick ----
    boot = bootstrap_micro_f1([r["rows"] for r in results], n=args.bootstrap, seed=0)
    print(f"\n================ micro F1, 95% bootstrap CI over {len(records)} contracts "
          f"({args.bootstrap} resamples, all repeats pooled) ================")
    for r, (f1, lo, hi) in zip(results, boot["versions"]):
        print(f"  {r['base']:40} {f1:.3f} [{lo:.3f} - {hi:.3f}]")
    if boot["diffs"]:
        print("paired differences (same resampled contracts for both; CI excluding 0 = difference holds up):")
    for (i, j), (d, lo, hi) in boot["diffs"].items():
        verdict = "excludes 0" if lo > 0 or hi < 0 else "includes 0"
        print(f"  {results[j]['base']} - {results[i]['base']}: {d:+.3f} [{lo:+.3f} - {hi:+.3f}]  {verdict}")


if __name__ == "__main__":
    main()
