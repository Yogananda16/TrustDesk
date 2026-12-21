"""Second pass: career, contact preferences, record source, and pledges.

Added after the first generator was in use. It draws from its own random
stream, seeded from the same seed, and runs after every other row is made, so
a dataset from an older version is unchanged except for these new fields
(the golden question set depends on that). Decision 0025.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from data.generators.constants import REFERENCE_DATE

# Separates this stream from the main one: same seed, different numbers.
STREAM_OFFSET = 1_000_003

DO_NOT_CALL_RATE = 0.06
DO_NOT_EMAIL_RATE = 0.04
EMPLOYED_RATE = 0.78
DUPLICATE_KEEPS_EMPLOYER = 0.7
PLEDGE_RATE = 0.12  # share of donors with a pledge

# Fictional employers, one generic name per sector.
EMPLOYERS = [
    ("Harborview Health", ["Physician", "Nurse Practitioner", "Hospital Administrator"]),
    ("Elm Street Capital", ["Portfolio Manager", "Analyst", "Managing Director"]),
    ("Northgate Software", ["Software Engineer", "Product Manager", "Engineering Director"]),
    ("Whitney Law Group", ["Partner", "Associate", "General Counsel"]),
    ("Long Wharf Public Schools", ["Teacher", "Principal", "Superintendent"]),
    ("Prospect Hill Consulting", ["Consultant", "Principal", "Senior Partner"]),
    ("Sound View Biotech", ["Research Scientist", "Lab Director", "Chief Scientific Officer"]),
    ("East Rock Media", ["Editor", "Producer", "Creative Director"]),
    ("City of New Haven", ["Policy Advisor", "Planner", "Department Head"]),
    ("Westville Architects", ["Architect", "Project Lead", "Founding Partner"]),
    ("Self-employed", ["Owner", "Founder", "Consultant"]),
]
RECORD_SOURCES = [
    ("Alumni directory self-update", 30),
    ("Gift form", 20),
    ("Event registration", 15),
    ("Class agent report", 10),
    ("Address service (NCOA)", 15),
    ("Data import", 10),
]
PLEDGE_DOLLARS = [5_000, 10_000, 25_000, 50_000, 100_000]
PLEDGE_WEIGHTS = [40, 30, 18, 8, 4]
PLEDGE_FUNDS = ["Scholarship Fund", "Capital Campaign", "Library Fund", "Annual Fund"]


def add_details(alumni: list[dict], gifts: list[dict], duplicates: list[dict], seed: int) -> list:
    """Fill the new alumni fields in place and return the pledge rows."""
    rng = random.Random(seed + STREAM_OFFSET)
    duplicate_of = {d["duplicate_id"]: d["original_id"] for d in duplicates}
    by_id = {a["id"]: a for a in alumni}

    # Originals first, so a duplicate can copy its original's employer.
    order = sorted(alumni, key=lambda a: (a["id"] in duplicate_of, a["id"]))
    for person in order:
        _preferences(rng, person)
        _career(rng, person, by_id.get(duplicate_of.get(person["id"])))
        _source(rng, person)
    return _pledges(rng, alumni, gifts)


def _preferences(rng: random.Random, person: dict) -> None:
    # "Do not contact" already means no calls and no email; the flags say so too.
    blocked = person["status"] == "do_not_contact"
    person["do_not_call"] = blocked or rng.random() < DO_NOT_CALL_RATE
    person["do_not_email"] = blocked or rng.random() < DO_NOT_EMAIL_RATE


def _career(rng: random.Random, person: dict, original: dict | None) -> None:
    roll = rng.random()
    if original is not None and roll < DUPLICATE_KEEPS_EMPLOYER:
        person["employer"], person["job_title"] = original["employer"], original["job_title"]
        return
    if person["status"] == "deceased" or person["class_year"] >= 2025 or roll > EMPLOYED_RATE:
        person["employer"], person["job_title"] = None, None
        return
    employer, titles = rng.choice(EMPLOYERS)
    # Later titles in each list are more senior; older classes lean senior.
    seniority = min(2, max(0, (REFERENCE_DATE.year - person["class_year"]) // 12))
    person["employer"] = employer
    person["job_title"] = titles[min(2, max(0, seniority + rng.choice([-1, 0, 0])))]


def _source(rng: random.Random, person: dict) -> None:
    names, weights = zip(*RECORD_SOURCES, strict=True)
    person["record_source"] = rng.choices(names, weights=weights)[0]
    person["source_updated_on"] = REFERENCE_DATE - timedelta(days=rng.randint(0, 6 * 365))


def _pledges(rng: random.Random, alumni: list[dict], gifts: list[dict]) -> list[dict]:
    donors = sorted({g["alumni_id"] for g in gifts})
    status_of = {a["id"]: a["status"] for a in alumni}
    pledges = []
    for alumni_id in donors:
        if status_of[alumni_id] == "deceased" or rng.random() >= PLEDGE_RATE:
            continue
        amount = rng.choices(PLEDGE_DOLLARS, weights=PLEDGE_WEIGHTS)[0] * 100
        pledged_on = date(2021, 1, 1) + timedelta(days=rng.randint(0, 4 * 365))
        due_by = pledged_on + timedelta(days=365 * rng.choice([3, 4, 5]))
        roll = rng.random()
        if roll < 0.15:
            status, paid = "fulfilled", amount
        elif roll < 0.2:
            status, paid = "cancelled", amount * rng.choice([0, 1, 2]) // 5
        else:
            status, paid = "open", amount * rng.randint(0, 4) // 5
        pledges.append(
            {
                "id": len(pledges) + 1,
                "alumni_id": alumni_id,
                "amount_cents": amount,
                "paid_cents": paid,
                "fund": rng.choice(PLEDGE_FUNDS),
                "pledged_on": pledged_on,
                "due_by": due_by,
                "status": status,
            }
        )
    return pledges
