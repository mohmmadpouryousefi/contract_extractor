"""Compare two runs (typically two models with the same prompt): accuracy, cost, latency, and where they disagree.

Usage (from the project root; run compare_runs.py for --a first if you want its consistent errors checked):
    uv run python scripts/compare_models.py --a gemini-3.5-flash-lite__v2 --b gemini-3.8-flash__v2 --split dev
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from contract_extractor.evaluate import FIELDS, canonical, evaluate_run, load_gold, summarize
from contract_extractor.pricing import cost_usd

RUNS = Path("data/runs")


def describe(name: str, records: list[dict]) -> tuple[pd.DataFrame, dict]:
    rows, statuses, metas = evaluate_run(RUNS / name, records)
    summary, micro = summarize(rows)
    m = pd.DataFrame(metas)
    costs = [cost_usd(meta) for meta in metas]
    info = {
        "ok": statuses.count("ok"),
        "micro_f1": micro["f1"],
        "precision": micro["precision"],
        "recall": micro["recall"],
        **{f: summary.f1[f] for f in FIELDS},
        "latency_p50_s": m.latency_s.median(),
        "latency_p95_s": m.latency_s.quantile(0.95),
        "input_tokens": m.input_tokens.sum(),
        "output_tokens": m.output_tokens.sum(),
        "thinking_tokens": m.thinking_tokens.sum(),
        "cost_usd": sum(costs) if None not in costs else float("nan"),
    }
    info["cost_per_1000_contracts_usd"] = info["cost_usd"] / max(info["ok"], 1) * 1000
    rows["answer"] = [canonical(f, json.loads(p)) for f, p in zip(rows.field, rows.pred)]
    rows["correct"] = rows.outcome == "correct"
    return rows, info


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--a", required=True, help="first run, e.g. the cheaper model")
    parser.add_argument("--b", required=True, help="second run")
    parser.add_argument("--split", default="dev", choices=["dev", "test"])
    args = parser.parse_args()

    records = load_gold(args.split)
    rows_a, info_a = describe(args.a, records)
    rows_b, info_b = describe(args.b, records)

    # ---- accuracy, cost, latency side by side ----
    table = pd.DataFrame({args.a: info_a, args.b: info_b})
    print(f"\n=== {args.a}  vs  {args.b}  ({args.split}, {len(records)} contracts) ===")
    print(table.to_string(float_format=lambda x: f"{x:,.0f}" if float(x).is_integer() else f"{x:,.3f}"))

    # ---- where do the two runs disagree, and who is right? ----
    cells = rows_a[["doc_id", "field", "gold", "answer", "correct"]].merge(
        rows_b[["doc_id", "field", "answer", "correct"]], on=["doc_id", "field"], suffixes=("_a", "_b"))
    cells["agree"] = cells.answer_a == cells.answer_b
    cells["who_is_right"] = [
        "both" if a and b else "only A" if a else "only B" if b else "neither"
        for a, b in zip(cells.correct_a, cells.correct_b)
    ]
    print("\nagreement x correctness (one row = one contract-field):")
    print(pd.crosstab(cells.agree.map({True: "agree", False: "disagree"}), cells.who_is_right, margins=True).to_string())

    wrong_a = ~cells.correct_a
    print(f"\nA is wrong on {wrong_a.sum()} contract-fields; B disagrees on {(wrong_a & ~cells.agree).sum()} of them.")
    print(f"Where both agree, A is wrong in {(~cells.correct_a[cells.agree]).mean():.0%}; "
          f"where they disagree, A is wrong in {(~cells.correct_a[~cells.agree]).mean():.0%}.")

    # ---- does B catch A's *consistent* errors (the ones repeated runs can't see)? ----
    stability_path = RUNS / args.a / f"stability_{args.split}.csv"
    if stability_path.exists():
        stab = pd.read_csv(stability_path)
        consistent = stab[stab.stable & (stab.pattern == "always wrong")][["doc_id", "field"]]
        hit = consistent.merge(cells, on=["doc_id", "field"])
        print(f"\nA's consistent errors (same wrong answer in every repeat): {len(hit)}")
        print(f"  B disagrees on {(~hit.agree).sum()}, and B is right on {hit.correct_b.sum()}")
        for _, c in hit.iterrows():
            flag = "disagree" if not c.agree else "agree   "
            print(f"  [{flag}] B {'right' if c.correct_b else 'wrong'}  {c.field:28} {c.doc_id[:45]}")

    print("\ndisagreements:")
    for _, c in cells[~cells.agree].iterrows():
        print(f"  {c.field:28} {c.doc_id[:45]}  ({c.who_is_right} right)")
        print(f"      gold = {c.gold[:100]}")
        print(f"      A    = {c.answer_a[:100]}")
        print(f"      B    = {c.answer_b[:100]}")

    out = RUNS / args.b / f"vs_{args.a}_{args.split}.csv"
    cells.to_csv(out, index=False)
    print(f"\nper contract-field comparison -> {out}")


if __name__ == "__main__":
    main()
