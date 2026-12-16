"""Pin the review-flag rules (contract_extractor.flags). Cases come from dev contracts, see notes/review_flags.md."""

from contract_extractor.flags import (
    date_before,
    date_order,
    disagreement,
    flag_contract,
    governing_law_places,
    law_conflict,
    metadata_quote,
    null_term,
    quote_problem,
)
from contract_extractor.verify import normalize


def d(year, month=None, day=None):
    return {"year": year, "month": month, "day": day}


def ev(value, quote=None):
    return {"value": value, "quote": quote}


# ---------- disagreement ----------

def test_disagreement_uses_scoring_normalization():
    assert not disagreement("governing_law", ["England and Wales", "England, United Kingdom; Wales, United Kingdom"])
    assert disagreement("governing_law", ["England", "English", "England"])
    assert not disagreement("termination_for_convenience", [True, True, True])
    assert not disagreement("termination_for_convenience", [False, None, False])  # same score every run
    assert disagreement("termination_for_convenience", [True, None, True])


# ---------- quote ----------

CONTRACT = normalize("This Agreement is governed by the laws of the State of Florida. Either party may terminate.")


def test_quote_verified_and_mentions_value():
    assert not quote_problem("governing_law", "Florida", "governed by the laws of the State of Florida", CONTRACT)


def test_quote_not_in_contract_or_missing():
    assert quote_problem("governing_law", "New York", "Governing Law: State of New Location: York", CONTRACT)
    assert quote_problem("governing_law", "Florida", None, CONTRACT)


def test_quote_that_does_not_mention_the_value():
    assert quote_problem("governing_law", "Texas", "governed by the laws of the State of Florida", CONTRACT)


def test_no_claim_no_quote_check():
    assert not quote_problem("termination_for_convenience", False, None, CONTRACT)
    assert not quote_problem("effective_date", None, None, CONTRACT)


# ---------- date order ----------

def test_date_before_compares_shared_parts_only():
    assert date_before(d(2019), d(2020, 1, 1))
    assert not date_before(d(2020), d(2020, 5, 1))  # same year, end month unknown: can't tell
    assert date_before(d(2020, 4, 30), d(2020, 5, 1))


def test_expiration_before_start_is_flagged():
    assert date_order({"expiration_date": ev(d(2018, 1, 1)), "effective_date": ev(d(2019, 1, 1)),
                       "agreement_date": ev(None)})
    assert not date_order({"expiration_date": ev("perpetual"), "effective_date": ev(d(2019, 1, 1))})


# ---------- metadata quote ----------

def test_edgar_footer_is_metadata():
    assert metadata_quote(d(2005, 12, 2), "Source: SOUTHERN STAR ENERGY INC., SB-2/A, 12/2/2005")
    assert not metadata_quote(d(2005, 12, 2), "This Agreement is dated December 2, 2005.")


# ---------- governing-law conflict ----------

def test_body_clause_and_summary_table_disagree():
    text = ("19.3 This Agreement shall be governed by the laws of the State of Florida. "
            "Summary of terms. Governing Law: State of New York, U.S.A.")
    assert governing_law_places(text) == {"florida", "new york"}
    assert law_conflict("State of New York, U.S.A.", text)
    assert not law_conflict("Florida; New York", text)


def test_incorporation_phrase_is_not_governing_law():
    text = ("Acme, a corporation organized under the laws of the State of Delaware, and Beta agree that this "
            "Agreement shall be governed by the laws of the State of New York.")
    assert governing_law_places(text) == {"new york"}


def test_laws_of_outside_governing_sentence_is_ignored():
    assert governing_law_places("Each party shall comply with the laws of the State of Texas.") == set()


def test_no_clause_no_conflict():
    assert not law_conflict(None, "There is no choice of law in this contract.")


# ---------- null expiration with a term clause ----------

def test_duration_term_with_null_expiration():
    text = normalize('The term of this Agreement shall be eighteen (18) months ("Term").')
    assert null_term(None, text)
    assert not null_term(d(2006, 10), text)


def test_notice_based_open_end_with_null_expiration():
    text = normalize("The Appointment may be terminated by either party giving the other at least 12 months' notice.")
    assert null_term(None, text)


def test_no_term_clause():
    assert not null_term(None, normalize("The parties agree to cooperate."))


# ---------- whole contract ----------

def test_failed_run_1_is_always_reviewed():
    rows = flag_contract(["parties"], [None, {}], "", "")
    assert rows[0]["failed"] and not rows[0]["disagreement"]
