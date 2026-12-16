"""Pin the matching and scoring rules. Any change here changes every reported score, so it must be deliberate."""

import pandas as pd
import pytest

from contract_extractor.evaluate import (
    bootstrap_micro_f1,
    canonical,
    dates_match,
    law_places,
    norm_name,
    same_answer,
    score_field,
    score_parties,
    stable,
    values_match,
)


def date(year, month=None, day=None):
    return {"year": year, "month": month, "day": day}


# ---------- governing law ----------

@pytest.mark.parametrize("gold, pred", [
    ("England, United Kingdom; Wales, United Kingdom", "England and Wales"),
    ("the State of New York, U.S.A.", "New York"),
    ("Ontario, Canada", "Ontario"),
    ("Germany", "Federal Republic of Germany"),
    ("China", "People's Republic of China"),
    ("PRC", "China"),
    ("Delaware", "Delaware, United States of America"),
    ("South Africa", "Republic of South Africa"),
])
def test_governing_law_format_variants_match(gold, pred):
    assert values_match("governing_law", gold, pred)


@pytest.mark.parametrize("gold, pred", [
    ("England", "English"),        # deliberate: an adjective is not a jurisdiction
    ("Florida", "New York"),
    ("Virginia, Texas", "Texas"),  # sets must be equal
    ("Czech Republic", "Czech"),   # only whole long forms are shortened, not every "republic"
])
def test_governing_law_real_differences_do_not_match(gold, pred):
    assert not values_match("governing_law", gold, pred)


def test_country_alone_is_kept():
    assert law_places("Canada") == {"canada"}


# ---------- dates ----------

def test_year_only_gold_matches_full_prediction():
    assert dates_match(date(2015), date(2015, 3, 1))


def test_missing_day_in_prediction_is_wrong_when_gold_has_it():
    assert not dates_match(date(2023, 2, 28), date(2023, 2))  # ArcGroup in v3


def test_perpetual_vs_date():
    assert dates_match("perpetual", "perpetual")
    assert not dates_match("perpetual", date(2020, 1, 1))


# ---------- scoring ----------

def test_wrong_value_is_fp_and_fn():
    assert score_field("governing_law", "Florida", "New York") == {"tp": 0, "fp": 1, "fn": 1, "tn": 0}


def test_null_cases():
    assert score_field("effective_date", None, None) == {"tp": 0, "fp": 0, "fn": 0, "tn": 1}
    assert score_field("effective_date", None, date(2020)) == {"tp": 0, "fp": 1, "fn": 0, "tn": 0}
    assert score_field("effective_date", date(2020), None) == {"tp": 0, "fp": 0, "fn": 1, "tn": 0}


def test_termination_false_counts_as_absent():
    assert score_field("termination_for_convenience", False, False)["tn"] == 1
    assert score_field("termination_for_convenience", False, True)["fp"] == 1
    assert score_field("termination_for_convenience", True, False)["fn"] == 1


def test_norm_name_drops_suffixes_and_punctuation():
    assert norm_name("Global Technologies, Ltd.") == "global technologies"


def test_exact_party_match_is_not_stolen_by_containment():
    gold = [{"name": "Acme Holdings"}, {"name": "Acme"}]
    pred = [{"name": "Acme"}, {"name": "Acme Holdings Inc."}]
    assert score_parties(gold, pred) == {"tp": 2, "fp": 0, "fn": 0, "tn": 0}


def test_party_typo_still_matches():
    assert score_parties([{"name": "FTE Networks"}], [{"name": "FRE Networks"}])["tp"] == 1


# ---------- canonical form (used for run-to-run stability) ----------

@pytest.mark.parametrize("a, b", [
    ("Germany", "Federal Republic of Germany"),
    ("England and Wales", "England, United Kingdom; Wales, United Kingdom"),
])
def test_canonical_agrees_with_matching(a, b):
    assert values_match("governing_law", a, b)
    assert canonical("governing_law", a) == canonical("governing_law", b)


def test_canonical_termination_false_is_null():
    # score_field treats False and None as the same answer for every gold value, so canonical() must too
    for gold in (True, False, None):
        assert score_field("termination_for_convenience", gold, False) == \
            score_field("termination_for_convenience", gold, None)
    assert canonical("termination_for_convenience", False) == canonical("termination_for_convenience", None)
    assert canonical("termination_for_convenience", True) != canonical("termination_for_convenience", None)



# ---------- run-to-run comparison: same_answer / stable must follow the scoring rules ----------

def test_party_typo_is_the_same_answer():
    a, b = [{"name": "FTE Networks"}], [{"name": "FRE Networks"}]
    assert score_parties(a, b)["tp"] == 1  # the scorer matches them ...
    assert same_answer("parties", a, b)  # ... so they are one answer
    assert stable("parties", [a, b, a])


def test_termination_false_and_null_are_the_same_answer():
    assert stable("termination_for_convenience", [False, None])
    assert not stable("termination_for_convenience", [True, None])


def test_non_transitive_party_matches_are_unstable():
    # 0.917 and 0.95 match, but the first and last only reach 0.870
    runs = [[{"name": "FTE Networks Inc"}], [{"name": "FRE Networks Inc"}], [{"name": "FRE Network Corp"}]]
    assert same_answer("parties", runs[0], runs[1])
    assert same_answer("parties", runs[1], runs[2])
    assert not same_answer("parties", runs[0], runs[2])
    assert not stable("parties", runs)


def test_placeholder_party_names_are_the_same_answer():
    # "[●]" normalizes to "" and matches nothing in score_parties, not even itself; identical answers must still agree
    a = [{"name": "Nuveen Fund Advisors, LLC"}, {"name": "[●]"}]
    assert same_answer("parties", a, a)
    assert same_answer("parties", a, [{"name": "Nuveen Fund Advisors"}, {"name": "[ * * * ]"}])  # both unmatched
    assert not same_answer("parties", a, [{"name": "Nuveen Fund Advisors, LLC"}])


def test_stable_compares_every_pair_not_just_run_1():
    # runs 2 and 3 each match run 1 but not each other
    runs = [[{"name": "FRE Networks Inc"}], [{"name": "FTE Networks Inc"}], [{"name": "FRE Network Corp"}]]
    assert same_answer("parties", runs[0], runs[1]) and same_answer("parties", runs[0], runs[2])
    assert not stable("parties", runs)


# ---------- bootstrap ----------

def rows_for(outcomes: dict[str, tuple[int, int, int]]) -> pd.DataFrame:
    return pd.DataFrame([{"doc_id": d, "tp": tp, "fp": fp, "fn": fn} for d, (tp, fp, fn) in outcomes.items()])


def test_bootstrap_is_deterministic_and_brackets_the_point_estimate():
    rows = rows_for({f"d{i}": (3, i % 2, i % 3 == 0) for i in range(20)})
    first = bootstrap_micro_f1([rows], n=500, seed=0)
    assert first == bootstrap_micro_f1([rows], n=500, seed=0)
    (point, lo, hi), = first["versions"]
    assert lo <= point <= hi


def test_paired_bootstrap_difference_of_identical_runs_is_zero():
    rows = rows_for({f"d{i}": (2, i % 2, 1) for i in range(10)})
    result = bootstrap_micro_f1([rows, rows.copy()], n=200, seed=1)
    assert result["diffs"][(0, 1)] == (0.0, 0.0, 0.0)
