"""Compare model extractions with gold labels, field by field."""

import json
import re
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from contract_extractor.gold import clean_alias

FIELDS = [
    "parties",
    "agreement_date",
    "effective_date",
    "expiration_date",
    "governing_law",
    "termination_for_convenience",
]

COMPANY_SUFFIXES = {"inc", "llc", "ltd", "limited", "corp", "corporation", "company", "co",
                    "plc", "lp", "llp", "gmbh", "ag", "sa", "the"}


# ---------- normalisation ----------

def norm_name(name: str) -> str:
    """'Global Technologies, Ltd.' -> 'global technologies'"""
    tokens = re.sub(r"[^a-z0-9 ]", " ", name.lower()).split()
    return " ".join(t for t in tokens if t not in COMPANY_SUFFIXES)


# CUAD often appends the country ("Ontario, Canada"); ignore country names when a region is also given
COUNTRY_WORDS = {"united kingdom", "uk", "u k", "united states", "usa", "u s a", "us", "u s", "america",
                 "canada", "china", "prc", "germany", "france", "japan", "india", "israel", "australia",
                 "netherlands", "switzerland", "singapore", "ireland", "italy", "spain", "sweden"}

# Long or abbreviated country names -> one short name. Whole cleaned phrases only, so e.g. "Czech Republic"
# is left alone. Long forms taken from CUAD's governing-law labels outside the test split.
COUNTRY_ALIASES = {
    "people s republic china": "china", "prc": "china",
    "federal republic germany": "germany",
    "republic kazakhstan": "kazakhstan",
    "republic south africa": "south africa",
    "united states america": "united states", "usa": "united states", "u s a": "united states",
    "us": "united states", "u s": "united states", "america": "united states",
    "uk": "united kingdom", "u k": "united kingdom",
}


def law_places(law: str) -> set[str]:
    """'England, United Kingdom; Wales, United Kingdom' -> {'england', 'wales'}
    'the State of New York, U.S.A.' -> {'new york'};  'England and Wales' -> {'england', 'wales'}
    'Federal Republic of Germany' -> {'germany'}"""
    places = set()
    for part in re.split(r";|,|\band\b", law.lower()):
        part = re.sub(r"\b(the|state|commonwealth|province|laws?|of)\b", " ", part)
        part = " ".join(re.sub(r"[^a-z ]", " ", part).split())
        if part:
            places.add(COUNTRY_ALIASES.get(part, part))
    regions = places - COUNTRY_WORDS
    return regions or places  # "Canada" alone stays {"canada"}


# ---------- matching ----------

def name_similarity(a: str, b: str) -> float:
    """1.0 = same name; 0.95 = one contains the other ("X Company" vs "X Company, a division of Y");
    otherwise spelling similarity (catches typos like "Communication" vs "Communications")."""
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if min(len(a), len(b)) >= 3 and (a in b or b in a):
        return 0.95
    return SequenceMatcher(None, a, b).ratio()


def dates_match(gold, pred) -> bool:
    """Compare only the parts the gold label specifies (year-only gold -> compare year)."""
    if isinstance(gold, str) or isinstance(pred, str):  # "perpetual"
        return gold == pred
    return all(gold[k] == pred.get(k) for k in ("year", "month", "day") if gold[k] is not None)


def values_match(field: str, gold, pred) -> bool:
    if field in ("agreement_date", "effective_date", "expiration_date"):
        return dates_match(gold, pred)
    if field == "governing_law":
        g, p = law_places(gold), law_places(pred)
        return bool(g) and g == p
    return gold == pred


# ---------- scoring ----------

def score_parties(gold: list | None, pred: list | None) -> dict:
    """Party-level counts: each gold party found = TP, missed = FN, extra predicted = FP."""
    gold, pred = gold or [], pred or []
    # score every (gold, pred) pair, then match the best pairs first, so that an exact
    # match is never "stolen" by a weaker containment match (parent vs. subsidiary)
    pairs = sorted(
        ((name_similarity(g["name"], p["name"]), gi, pi) for gi, g in enumerate(gold) for pi, p in enumerate(pred)),
        reverse=True,
    )
    used_gold, used_pred = set(), set()
    for score, gi, pi in pairs:
        if score >= 0.9 and gi not in used_gold and pi not in used_pred:
            used_gold.add(gi)
            used_pred.add(pi)
    tp = len(used_gold)
    return {"tp": tp, "fp": len(pred) - tp, "fn": len(gold) - tp, "tn": int(not gold and not pred)}


def score_field(field: str, gold, pred) -> dict:
    """Field-level counts for one document. A wrong value counts as both FP and FN."""
    if field == "parties":
        return score_parties(gold, pred)
    if field == "termination_for_convenience":  # boolean: "present" means True
        gold, pred = (gold or None), (pred or None)
    if gold is None and pred is None:
        return {"tp": 0, "fp": 0, "fn": 0, "tn": 1}
    if gold is None:
        return {"tp": 0, "fp": 1, "fn": 0, "tn": 0}
    if pred is None:
        return {"tp": 0, "fp": 0, "fn": 1, "tn": 0}
    if values_match(field, gold, pred):
        return {"tp": 1, "fp": 0, "fn": 0, "tn": 0}
    return {"tp": 0, "fp": 1, "fn": 1, "tn": 0}


def outcome(counts: dict) -> str:
    if counts["fp"] and counts["fn"]:
        return "wrong"
    if counts["fp"]:
        return "extra"   # predicted something that is not in the gold
    if counts["fn"]:
        return "missed"
    return "correct"


# ---------- whole runs ----------

GOLD_PATH = Path("data/processed/gold.jsonl")


def load_gold(split: str, path: Path = GOLD_PATH) -> list[dict]:
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return [r for r in records if r["split"] == split]


def evaluate_run(run_dir: Path, records: list[dict]) -> tuple[pd.DataFrame, list[str], list[dict]]:
    """Score every (contract, field) of one run. Returns (rows, statuses, metas)."""
    rows, statuses, metas = [], [], []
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
    return pd.DataFrame(rows), statuses, metas


def summarize(rows: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Per-field precision/recall/F1 and the micro averages over all fields."""
    summary = rows.groupby("field")[["tp", "fp", "fn", "tn"]].sum().reindex(FIELDS)
    summary["precision"] = summary.tp / (summary.tp + summary.fp)
    summary["recall"] = summary.tp / (summary.tp + summary.fn)
    summary["f1"] = 2 * summary.precision * summary.recall / (summary.precision + summary.recall)
    total = summary[["tp", "fp", "fn"]].sum()
    p, r = total.tp / (total.tp + total.fp), total.tp / (total.tp + total.fn)
    return summary, {"precision": p, "recall": r, "f1": 2 * p * r / (p + r)}


def bootstrap_micro_f1(versions: list[pd.DataFrame], n: int = 2000, seed: int = 0) -> dict:
    """95% bootstrap CIs for micro F1, resampling *contracts* (not rows: parties have several rows per contract).

    `versions` are row tables from evaluate_run (repeats of one version concatenated). Every resample draws the
    same contracts for all versions, so the CI of a difference is paired. Returns
    {"versions": [(f1, lo, hi), ...], "diffs": {(i, j): (f1_j - f1_i, lo, hi)}}.
    """
    docs = sorted(set().union(*(set(v.doc_id) for v in versions)))
    per_doc = [v.groupby("doc_id")[["tp", "fp", "fn"]].sum().reindex(docs, fill_value=0).to_numpy(float)
               for v in versions]
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(docs), size=(n, len(docs)))
    weights = np.stack([np.bincount(d, minlength=len(docs)) for d in draws])  # (n, docs): times each doc is drawn

    def f1(totals: np.ndarray) -> np.ndarray:  # micro F1 = 2TP / (2TP + FP + FN)
        tp, fp, fn = totals[..., 0], totals[..., 1], totals[..., 2]
        denom = 2 * tp + fp + fn
        return np.divide(2 * tp, denom, out=np.full_like(tp, np.nan), where=denom > 0)

    point = [float(f1(p.sum(axis=0))) for p in per_doc]
    samples = [f1(weights @ p) for p in per_doc]

    def ci(x: np.ndarray) -> tuple[float, float]:
        lo, hi = np.nanpercentile(x, [2.5, 97.5])
        return float(lo), float(hi)

    return {
        "versions": [(point[i], *ci(samples[i])) for i in range(len(versions))],
        "diffs": {(i, j): (point[j] - point[i], *ci(samples[j] - samples[i]))
                  for i in range(len(versions)) for j in range(i + 1, len(versions))},
    }


def canonical(field: str, value) -> str:
    """A normalized, printable form of a predicted value. For run-to-run comparison use same_answer()/stable():
    party names match by similarity >= 0.9, which no canonical string can express.
    False and None are the same answer for termination_for_convenience, as in score_field."""
    if value in (None, [], False):
        return "null"
    if field == "parties":
        return json.dumps(sorted(norm_name(p["name"]) for p in value))
    if field == "governing_law":
        return json.dumps(sorted(law_places(value)))
    return json.dumps(value, sort_keys=True)


def same_answer(field: str, a, b) -> bool:
    """True if the scorer's matching rules treat two predicted answers as the same.
    Parties reuse score_parties itself, so the two rules can't drift apart."""
    if field == "parties":
        # Names that normalize to nothing ("[●]", "[ * * * ]") never match anything in score_parties, not even
        # themselves; the scorer counts each as one unmatched party. So compare how many there are, and match
        # the rest with score_parties.
        a, b = a or [], b or []
        named_a = [p for p in a if norm_name(p["name"])]
        named_b = [p for p in b if norm_name(p["name"])]
        if len(a) - len(named_a) != len(b) - len(named_b):
            return False
        return score_parties(named_a, named_b)["tp"] == len(named_a) == len(named_b)
    if field == "termination_for_convenience":
        return bool(a) == bool(b)  # scoring treats null and false alike
    return canonical(field, a) == canonical(field, b)


def stable(field: str, values: list) -> bool:
    """True if every pair of runs gives the same answer. Every pair, not "each run vs. run 1": the party match
    is not transitive (A~B and A~C don't imply B~C)."""
    return all(same_answer(field, a, b) for a, b in combinations(values, 2))
