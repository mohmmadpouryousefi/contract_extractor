"""Signals that an extracted field should be checked by a human.

Uses only the model's output and the contract text, never gold labels, so the same code can run in production.
Each signal and the dev case that motivated it are documented in notes/review_flags.md.
"""

import re

from contract_extractor.evaluate import canonical, law_places
from contract_extractor.verify import check_quote, value_in_quote

SIGNALS = ["disagreement", "quote", "date_order", "metadata_quote", "law_conflict", "null_term"]


def claimed(value) -> bool:
    """Did the model assert something? null, [] and False (= no termination for convenience) assert nothing."""
    return value not in (None, [], False)


# ---------- 1. disagreement between runs ----------

def disagreement(field: str, values: list) -> bool:
    """True if the runs give different answers after the scoring normalization."""
    return len({canonical(field, v) for v in values}) > 1


# ---------- 2. quote does not support the value ----------

def quote_problem(field: str, value, quote: str | None, contract_norm: str) -> bool:
    """A claimed value whose quote is missing, not found verbatim, or doesn't mention the value."""
    if not claimed(value):
        return False
    status, _ = check_quote(quote, contract_norm)
    return status != "verified" or value_in_quote(field, value, quote) is False


# ---------- 3. expiration before the start ----------

def date_before(a: dict, b: dict) -> bool:
    """a < b, comparing only the parts both partial dates have (year, then month, then day)."""
    for part in ("year", "month", "day"):
        x, y = a.get(part), b.get(part)
        if x is None or y is None:
            return False
        if x != y:
            return x < y
    return False


def date_order(extraction: dict) -> bool:
    """Expiration date earlier than the effective or agreement date."""
    end = (extraction.get("expiration_date") or {}).get("value")
    if not isinstance(end, dict):  # null or "perpetual"
        return False
    starts = [(extraction.get(f) or {}).get("value") for f in ("effective_date", "agreement_date")]
    return any(isinstance(s, dict) and date_before(end, s) for s in starts)


# ---------- 4. quote is filing metadata ----------

# EDGAR page footer, e.g. "Source: SOUTHERN STAR ENERGY INC., SB-2/A, 12/2/2005"
METADATA_RE = re.compile(r"\bsource:\s*[^,]+,[^,]*,\s*\d{1,2}/\d{1,2}/\d{2,4}", re.IGNORECASE)


def metadata_quote(value, quote: str | None) -> bool:
    return claimed(value) and bool(quote) and bool(METADATA_RE.search(quote))


# ---------- 5. another governing-law place in the text ----------

PLACE = r"[A-Z][A-Za-z.']*(?:\s+[A-Z][A-Za-z.']*){0,3}"
LAWS_OF_RE = re.compile(rf"\blaws?\s+of\s+(?:the\s+)?((?:(?:State|Commonwealth|Province|Republic)\s+of\s+)?{PLACE})")
TABLE_RE = re.compile(rf"Governing\s+Law:\s*((?:the\s+)?(?:State\s+of\s+)?{PLACE})")
GOVERN_CONTEXT_RE = re.compile(r"govern|constru", re.IGNORECASE)
CORPORATE_RE = re.compile(r"(organi[sz]ed|incorporated|existing|formed|registered)\s+(and\s+existing\s+)?under\s+(the\s+)?$",
                          re.IGNORECASE)


def governing_law_places(text: str) -> set[str]:
    """Places named as governing law anywhere in the contract: 'laws of [the State of] X' in a sentence about
    governing/construing, and 'Governing Law: X' in summary tables. Corporate-status phrases are ignored."""
    places = set()
    flat = " ".join(text.split())
    for sentence in re.split(r"(?<=[.;])\s+", flat):
        for m in TABLE_RE.finditer(sentence):
            places |= law_places(m.group(1))
        if not GOVERN_CONTEXT_RE.search(sentence):
            continue
        for m in LAWS_OF_RE.finditer(sentence):
            if CORPORATE_RE.search(sentence[max(0, m.start() - 45):m.start()]):
                continue
            places |= law_places(m.group(1))
    return places


def law_conflict(answer: str | None, contract_text: str) -> bool:
    """The contract names a governing-law place that the answer doesn't contain (or the answer is null)."""
    found = governing_law_places(contract_text)
    return bool(found - (law_places(answer) if answer else set()))


# ---------- 6. no expiration date although the text has a term clause ----------

NUMBER = r"(?:\w+[\s-]*)?\(?\d+\)?"
TERM_RES = [
    # a stated duration: "the term of this Agreement shall be eighteen (18) months"
    re.compile(rf"\bterm of this agreement shall (?:be|continue|remain|last|commence)[^.]{{0,120}}?{NUMBER}\s*(?:years?|months?)\b"),
    re.compile(rf"\b(?:initial|primary) term of[^.]{{0,60}}?{NUMBER}\s*(?:years?|months?)\b"),
    # open-ended, ended by notice: "may be terminated by either party giving the other at least 12 months' notice"
    re.compile(r"\bmay be terminated by either party[^.]{0,40}?(?:giving|providing|upon|on|with)[^.]{0,60}?notice"),
    re.compile(r"\bshall continue (?:in (?:full )?(?:force and )?effect )?until terminated\b"),
]


def null_term(expiration_value, contract_norm: str) -> bool:
    """Expiration is null although the contract states a term or an open-ended, notice-based end."""
    return expiration_value is None and any(r.search(contract_norm) for r in TERM_RES)


# ---------- all signals for one contract ----------

def flag_contract(fields: list[str], runs: list[dict], contract_text: str, contract_norm: str) -> list[dict]:
    """One row per field with every signal. runs[0] is the answer shipped to the user; runs[1:] only feed
    `disagreement`. Each run is an extraction dict (field -> {value, quote}) or None if that run failed."""
    first = runs[0]
    rows = []
    for field in fields:
        if first is None:  # run 1 failed: nothing to ship, always review
            rows.append({"field": field, "failed": True, **{s: False for s in SIGNALS},
                         "disagreement_2runs": False})
            continue
        item = first.get(field) or {}
        value, quote = item.get("value"), item.get("quote")
        values = [(r.get(field) or {}).get("value") if r else None for r in runs]
        rows.append({
            "field": field,
            "failed": False,
            "disagreement": disagreement(field, values),
            "disagreement_2runs": disagreement(field, values[:2]),
            "quote": quote_problem(field, value, quote, contract_norm),
            "date_order": field == "expiration_date" and date_order(first),
            "metadata_quote": metadata_quote(value, quote),
            "law_conflict": field == "governing_law" and law_conflict(value, contract_text),
            "null_term": field == "expiration_date" and null_term(value, contract_norm),
        })
    return rows
