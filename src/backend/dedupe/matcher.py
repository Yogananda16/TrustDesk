"""Rule-based duplicate matcher: score pairs of alumni records and say why.

No model, no database. Input is a list of alumni rows (dicts); output is
candidate pairs with a score and readable reasons. A person reviews them
later; nothing here changes data.

How a pair is scored: add points for evidence the records are one person
(same or related name, same class year and school, same email, phone or
address), subtract for evidence they are not. A missing field is neither:
it adds nothing and takes nothing away.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from backend.dedupe.nicknames import related_first_names

# A pair is proposed at or above this score (decision 0018).
THRESHOLD = 7.0

# Points. Names carry most of the weight, then class year, then contact details.
LAST_EXACT = 3.0
LAST_FORMER = 3.0  # one record's last name is the other's former last name
LAST_TYPO = 2.5  # one slip: a swapped, dropped or doubled letter
FIRST_EXACT = 2.0
FIRST_NICKNAME = 1.5
FIRST_DIFFERENT = -3.0  # a different first name outweighs a shared surname
CLASS_YEAR_SAME = 2.0
SCHOOL_SAME = 1.0
SCHOOL_DIFFERENT = -1.0
DEGREE_SAME = 0.5
EMAIL_SAME = 4.0
PHONE_SAME = 1.5  # the synthetic phone numbers collide often, so this is weak
ADDRESS_SAME = 3.0
CITY_SAME = 0.5

MIN_TYPO_LENGTH = 4  # a one-letter slip in a 3-letter name is a different name


@dataclass(frozen=True)
class Candidate:
    """A proposed duplicate pair. `id_a` is always the smaller id."""

    id_a: int
    id_b: int
    score: float
    reasons: tuple[str, ...]


def _norm(value: object) -> str:
    return " ".join(str(value).lower().split()) if value else ""


def _one_slip(a: str, b: str) -> bool:
    """True when the names differ by exactly one swap, drop, double or replacement."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diffs = [i for i in range(len(a)) if a[i] != b[i]]
        if len(diffs) == 1:
            return True
        return (
            len(diffs) == 2
            and diffs[1] == diffs[0] + 1
            and (a[diffs[0]] == b[diffs[1]] and a[diffs[1]] == b[diffs[0]])
        )
    short, long_ = sorted((a, b), key=len)
    return any(long_[:i] + long_[i + 1 :] == short for i in range(len(long_)))


def _first_names(record: dict) -> set[str]:
    return {n for n in (_norm(record.get("first_name")), _norm(record.get("preferred_name"))) if n}


def _score_names(a: dict, b: dict) -> tuple[float, list[str]]:
    points, reasons = 0.0, []
    last_a, last_b = _norm(a.get("last_name")), _norm(b.get("last_name"))
    if last_a and last_a == last_b:
        points += LAST_EXACT
        reasons.append("same last name")
    elif last_a and last_a == _norm(b.get("former_last_name")):
        points += LAST_FORMER
        reasons.append(f"last name '{a['last_name']}' is the other record's former name")
    elif last_b and last_b == _norm(a.get("former_last_name")):
        points += LAST_FORMER
        reasons.append(f"last name '{b['last_name']}' is the other record's former name")
    elif min(len(last_a), len(last_b)) >= MIN_TYPO_LENGTH and _one_slip(last_a, last_b):
        points += LAST_TYPO
        reasons.append(f"last names differ by one typo ('{a['last_name']}' / '{b['last_name']}')")

    firsts_a, firsts_b = _first_names(a), _first_names(b)
    if firsts_a & firsts_b:
        points += FIRST_EXACT
        reasons.append("same first name")
    elif any(related_first_names(x, y) for x in firsts_a for y in firsts_b):
        points += FIRST_NICKNAME
        reasons.append(f"first names are nicknames ('{a['first_name']}' / '{b['first_name']}')")
    elif firsts_a and firsts_b:
        points += FIRST_DIFFERENT
        reasons.append(f"different first names ('{a['first_name']}' / '{b['first_name']}')")
    return points, reasons


def _score_background(a: dict, b: dict) -> tuple[float, list[str]]:
    points, reasons = 0.0, []
    if a.get("class_year") == b.get("class_year"):
        points += CLASS_YEAR_SAME
        reasons.append(f"same class year ({a['class_year']})")
    if _norm(a.get("school")) == _norm(b.get("school")):
        points += SCHOOL_SAME
        reasons.append("same school")
    else:
        points += SCHOOL_DIFFERENT
        reasons.append("different school")
        return points, reasons
    if _norm(a.get("degree")) == _norm(b.get("degree")):
        points += DEGREE_SAME
        reasons.append("same degree")
    return points, reasons


def _score_contact(a: dict, b: dict) -> tuple[float, list[str]]:
    points, reasons = 0.0, []
    for field, weight, label in (
        ("email", EMAIL_SAME, "same email"),
        ("phone", PHONE_SAME, "same phone"),
    ):
        value = _norm(a.get(field))
        if value and value == _norm(b.get(field)):
            points += weight
            reasons.append(label)
    street_a = (_norm(a.get("address_line1")), _norm(a.get("postal_code")))
    street_b = (_norm(b.get("address_line1")), _norm(b.get("postal_code")))
    if street_a[0] and street_a == street_b:
        points += ADDRESS_SAME
        reasons.append("same street address")
    elif _norm(a.get("city")) and _norm(a.get("city")) == _norm(b.get("city")):
        points += CITY_SAME
        reasons.append("same city")
    for field in ("email", "phone"):
        if not _norm(a.get(field)) or not _norm(b.get(field)):
            reasons.append(f"{field} missing on one record (no effect)")
    return points, reasons


def score_pair(a: dict, b: dict) -> Candidate:
    """Score one pair, whatever the score. Reasons are in the order they were found."""
    total, reasons = 0.0, []
    for part in (_score_names, _score_background, _score_contact):
        points, why = part(a, b)
        total += points
        reasons.extend(why)
    low, high = sorted((a["id"], b["id"]))
    return Candidate(low, high, round(total, 2), tuple(reasons))


def find_duplicates(records: list[dict], threshold: float = THRESHOLD) -> list[Candidate]:
    """Return candidate pairs scoring at least `threshold`, best first.

    Only records with the same class year are compared (the "block"). That keeps
    the work small, and it means a record with a wrong class year is never matched.
    """
    blocks: dict[object, list[dict]] = defaultdict(list)
    for record in records:
        blocks[record.get("class_year")].append(record)
    found = [
        candidate
        for block in blocks.values()
        for a, b in combinations(block, 2)
        if (candidate := score_pair(a, b)).score >= threshold
    ]
    return sorted(found, key=lambda c: (-c.score, c.id_a, c.id_b))
