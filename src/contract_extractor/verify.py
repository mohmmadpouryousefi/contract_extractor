"""Check that each quote the model returned really appears in the contract text."""

import re

from rapidfuzz import fuzz

from contract_extractor.evaluate import norm_name

NEAR_MATCH_THRESHOLD = 90  # 0-100; below this the quote is treated as not found

QUOTE_CHARS = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "–": "-", "—": "-"})


def normalize(text: str) -> str:
    """Lowercase, unify quote/dash characters, collapse all whitespace (CUAD text has odd line breaks)."""
    return " ".join(text.translate(QUOTE_CHARS).lower().split())


def check_quote(quote: str | None, contract_norm: str) -> tuple[str, float]:
    """Return (status, score). contract_norm must already be normalize()d.

    verified  - quote appears exactly (after normalization)
    near      - small differences (OCR noise, a dropped word): score >= threshold
    not_found - no passage of the contract is close to the quote
    no_quote  - the model gave a value but no quote
    """
    if not quote or not quote.strip():
        return "no_quote", 0.0
    q = normalize(quote)
    if q in contract_norm:
        return "verified", 100.0
    score = fuzz.partial_ratio(q, contract_norm)
    return ("near" if score >= NEAR_MATCH_THRESHOLD else "not_found"), round(score, 1)


def value_in_quote(field: str, value, quote: str | None) -> bool | None:
    """Light consistency check: does the quote actually mention the extracted value?
    Only for fields where the value is literally written in the text."""
    if not quote or value is None:
        return None
    q = normalize(quote)
    if field == "governing_law":
        return normalize(value.split(";")[0].split(",")[0]) in q
    if field == "parties":
        words = [w for w in (party_word(p["name"]) for p in value if p.get("name")) if w]
        if not words:  # no name with a usable word: nothing to check
            return None
        q_words = f" {' '.join(re.sub(r'[^a-z0-9 ]', ' ', q).split())} "
        return any(f" {w} " in q_words for w in words)
    return None


def party_word(name: str) -> str | None:
    """The first distinctive word of a party name, or None if it has no word at all.
    Skips "The" and company suffixes (as norm_name does) and words shorter than 3 letters when a longer one
    exists, so "The Babcock & Wilcox Company" -> "babcock", not "the"."""
    words = norm_name(name).split()
    long_words = [w for w in words if len(w) >= 3]
    return (long_words or words or [None])[0]
