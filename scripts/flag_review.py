"""Measure the review flags: how many errors they catch vs. how many fields they send to a human.

The flags (contract_extractor.flags) never read gold labels; this script joins them with the scored outcome of
run 1 afterwards. Protocol: notes/review_flags.md.

Usage (from the project root; needs the raw contract text and the repeats <base>__r2, <base>__r3):
    uv run python scripts/flag_review.py --base gemini-3.5-flash-lite__v2 --split dev
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from contract_extractor.evaluate import FIELDS, evaluate_run, load_gold
from contract_extractor.flags import SIGNALS, flag_contract
from contract_extractor.verify import normalize

RUNS = Path("data/runs")


def load_extraction(run_dir: Path, doc_id: str) -> dict | None:
    path = run_dir / f"{doc_id}.json"
    if not path.exists():
        return None
    result = json.loads(path.read_text(encoding="utf-8"))
    return result["extraction"] if result["status"] == "ok" else None


def compute_flags(base: str, records: list[dict]) -> pd.DataFrame:
    run_dirs = [RUNS / base, *sorted(RUNS.glob(f"{base}__r*"), key=lambda p: int(p.name.rsplit("__r", 1)[1]))]
    rows = []
    for rec in records:
        text = Path(rec["txt_path"]).read_text(encoding="utf-8", errors="ignore")
        runs = [load_extraction(d, rec["doc_id"]) for d in run_dirs]
        fields = [f for f in FIELDS if f not in rec["skip_fields"]]
        for row in flag_contract(fields, runs, text, normalize(text)):
            rows.append({"doc_id": rec["doc_id"], **row})
    print(f"{len(run_dirs)} runs: {', '.join(d.name for d in run_dirs)}")
    return pd.DataFrame(rows)


def line(name: str, flagged: pd.Series, error: pd.Series) -> dict:
    n_flag, n_err = int(flagged.sum()), int(error.sum())
    caught = int((flagged & error).sum())
    return {
        "signal": name,
        "flagged": n_flag,
        "flag_rate": n_flag / len(flagged),
        "errors_caught": caught,
        "recall": caught / n_err if n_err else float("nan"),
        "precision": caught / n_flag if n_flag else float("nan"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="run 1 of the prompt version, e.g. gemini-3.5-flash-lite__v2")
    parser.add_argument("--split", default="dev", choices=["dev", "test", "unused"])
    args = parser.parse_args()

    records = load_gold(args.split)
    flags = compute_flags(args.base, records)
    scored, _, _ = evaluate_run(RUNS / args.base, records)  # gold enters only here
    cells = flags.merge(scored[["doc_id", "field", "outcome", "gold", "pred"]], on=["doc_id", "field"], how="inner")
    assert len(cells) == len(scored), "every scored cell must have flags"
    error = cells.outcome != "correct"

    signals = ["failed", *SIGNALS]
    print(f"\n=== review flags: {args.base} on {args.split} "
          f"({len(cells)} contract-fields, {int(error.sum())} with an error in run 1) ===")

    alone = [line(s, cells[s], error) for s in signals if cells[s].any() or s != "failed"]
    alone.append(line("disagreement (runs 1-2 only)", cells["disagreement_2runs"], error))
    print("\neach signal alone:")
    print(pd.DataFrame(alone).to_string(index=False, float_format=lambda x: f"{x:.2f}"))

    cumulative, any_flag = [], pd.Series(False, index=cells.index)
    for s in signals:
        any_flag = any_flag | cells[s]
        cumulative.append(line(f"+ {s}", any_flag, error))
    print("\ncumulative (a cell goes to review if any signal so far fires):")
    print(pd.DataFrame(cumulative).to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    rate, recall = any_flag.mean(), (any_flag & error).sum() / error.sum()
    print(f"\nall signals: review {rate:.0%} of fields, catch {recall:.0%} of errors "
          f"(random flags at the same rate would catch ~{rate:.0%}).")

    print("\nper field (all signals):")
    per_field = pd.DataFrame([line(f, any_flag[cells.field == f], error[cells.field == f]) for f in FIELDS])
    print(per_field.rename(columns={"signal": "field"}).to_string(index=False, float_format=lambda x: f"{x:.2f}"))

    missed = cells[error & ~any_flag]
    print(f"\n{len(missed)} errors not flagged:")
    for _, c in missed.iterrows():
        print(f"  {c.field:28} {c.doc_id[:45]}  ({c.outcome})  gold={c.gold[:60]}  pred={c.pred[:60]}")

    cells["any_flag"] = any_flag
    cells["error"] = error
    # "_fixed": pairwise disagreement (after 6063834). The committed review_flags_<split>.csv are the frozen record.
    out = RUNS / args.base / f"review_flags_{args.split}_fixed.csv"
    cells.to_csv(out, index=False)
    print(f"\nper contract-field flags -> {out}")


if __name__ == "__main__":
    main()
