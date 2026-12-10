import re

DATE_RE = re.compile(r"^\s*(\[\]|\d{1,2})/(\[\]|\d{1,2})/(\d{2}|\d{4})\s*$")


def parse_date(text: str) -> dict | None:
    """'4/25/18' -> {'year': 2018, 'month': 4, 'day': 25}; '[]/[]/2015' -> {'year': 2015, ...}
    If several dates are given ('07/31/2000; 07/[]/2000'), the first parseable one is used."""
    for part in text.split(";"):
        m = DATE_RE.match(part)
        if m:
            break
    else:
        return None
    month, day, year = m.groups()
    year = int(year)
    if year < 100:  # two-digit year: CUAD contracts are from ~1990s to 2020
        year += 2000 if year <= 30 else 1900
    return {
        "year": year,
        "month": None if month == "[]" else int(month),
        "day": None if day == "[]" else int(day),
    }


def parse_parties(text: str) -> list[dict]:
    """'PivX Corporation ("PivX"); Detto Technologies ("Detto")' -> [{'name': ..., 'alias': ...}, ...]"""
    parties = []
    for piece in text.split(";"):
        piece = piece.strip()
        name = piece.split("(")[0].strip().rstrip(",")
        # skip boilerplate like '(A and B, collectively the "Parties")' or 'A and B (collectively ...)'
        if not name or ("collectively" in piece.lower() and " and " in name):
            continue
        alias_match = re.search(r'\(\s*["“]([^"”]+)["”]', piece)
        parties.append(
            {"name": name, "alias": alias_match.group(1) if alias_match else None})
    return parties


def is_empty(value) -> bool:
    return value is None or (isinstance(value, float) and value != value) or str(value).strip() in ("", "[]")


def gold_from_row(row) -> tuple[dict, list[str]]:
    """Convert one CUAD row into our schema's values. Returns (gold, problems)."""
    gold, problems = {}, []

    raw = row["Parties-Answer"]
    gold["parties"] = None if is_empty(raw) else parse_parties(str(raw))

    for field, col in [("agreement_date", "Agreement Date-Answer"), ("effective_date", "Effective Date-Answer")]:
        raw = row[col]
        if is_empty(raw):
            gold[field] = None
        else:
            gold[field] = parse_date(str(raw))
            if gold[field] is None:
                problems.append(f"{field}: {raw!r}")

    raw = row["Expiration Date-Answer"]
    if is_empty(raw):
        gold["expiration_date"] = None
    elif str(raw).strip().lower() == "perpetual":
        gold["expiration_date"] = "perpetual"
    else:
        gold["expiration_date"] = parse_date(str(raw))
        if gold["expiration_date"] is None:
            problems.append(f"expiration_date: {raw!r}")

    raw = row["Governing Law-Answer"]
    gold["governing_law"] = None if is_empty(raw) else str(raw).strip()

    raw = str(row["Termination For Convenience-Answer"]).strip().lower()
    if raw in ("yes", "no"):
        gold["termination_for_convenience"] = raw == "yes"
    else:
        gold["termination_for_convenience"] = None
        problems.append(f"termination_for_convenience: {raw!r}")

    return gold, problems
