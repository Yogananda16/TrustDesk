"""Seeded generator for synthetic alumni data, with planted duplicates.

Same seed in, same data out. Nothing here is real: names come from Faker,
emails use example.* domains, and phone numbers use the fictional 555-01xx range.

The "answer key" (which records are the same person, and which only look alike)
is returned separately from the table rows. It is never stored in the app tables.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import partial

from faker import Faker

from data.generators.constants import (
    APPEALS,
    AREA_CODES,
    DUPLICATE_KINDS,
    EMAIL_DOMAINS,
    EVENT_CITIES,
    EVENT_START,
    EVENT_TYPES,
    FIRST_GIFT_DATE,
    FUND_WEIGHTS,
    FUNDS,
    GIFT_TIER_WEIGHTS,
    GIFT_TIERS_DOLLARS,
    NICKNAMES,
    REFERENCE_DATE,
    SCHOOL_WEIGHTS,
    SCHOOLS,
    STAFF,
)
from data.generators.details import add_details

EVENT_COUNT = 40
DONOR_RATE = 0.35
ATTENDEE_RATE = 0.18
OFFICER_ASSIGNED_RATE = 0.25
DECEASED_GIFT_CUTOFF = date(2023, 12, 31)


@dataclass
class Dataset:
    staff_users: list[dict] = field(default_factory=list)
    alumni: list[dict] = field(default_factory=list)
    gifts: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    event_attendance: list[dict] = field(default_factory=list)
    pledges: list[dict] = field(default_factory=list)
    # Answer key. Kept out of the database on purpose.
    duplicate_truth: list[dict] = field(default_factory=list)
    lookalike_truth: list[dict] = field(default_factory=list)
    parameters: dict = field(default_factory=dict)


def generate(
    seed: int = 42,
    alumni_count: int = 5000,
    duplicate_rate: float = 0.05,
    lookalike_rate: float = 0.01,
) -> Dataset:
    """Build a full dataset. `alumni_count` is the total number of alumni rows.

    `duplicate_rate` is the share of rows that are a second record of someone
    already in the table. `lookalike_rate` is the share that are a different
    person who happens to share a name with someone else.
    """
    rng = random.Random(seed)
    fake = Faker("en_US")
    fake.seed_instance(seed)

    duplicate_count = round(alumni_count * duplicate_rate)
    lookalike_count = round(alumni_count * lookalike_rate)
    people_count = alumni_count - duplicate_count - lookalike_count
    if people_count < 10:
        raise ValueError("alumni_count is too small for these rates")

    staff = _make_staff(rng, fake)
    officer_ids = [s["id"] for s in staff if s["role"] == "gift_officer"]
    used_emails: set[str] = set()

    # Records carry a temporary "_k" key until final ids are assigned after shuffling.
    records = [_make_person(rng, fake, k, officer_ids, used_emails) for k in range(people_count)]

    duplicate_sources = rng.sample(range(people_count), duplicate_count)
    duplicate_pairs: list[tuple[int, int, list[str]]] = []
    for offset, source_key in enumerate(duplicate_sources):
        new_key = people_count + offset
        variant, kinds = _make_duplicate(rng, fake, records[source_key], new_key, used_emails)
        records.append(variant)
        duplicate_pairs.append((source_key, new_key, kinds))

    remaining = sorted(set(range(people_count)) - set(duplicate_sources))
    lookalike_sources = rng.sample(remaining, lookalike_count)
    lookalike_pairs: list[tuple[int, int]] = []
    for offset, source_key in enumerate(lookalike_sources):
        new_key = people_count + duplicate_count + offset
        records.append(
            _make_lookalike(rng, fake, records[source_key], new_key, officer_ids, used_emails)
        )
        lookalike_pairs.append((source_key, new_key))

    # Gifts and attendance are made per real person, then split across duplicate records.
    gifts_by_key: dict[int, list[dict]] = {}
    events = _make_events(rng)
    attendance_by_key: dict[int, list[int]] = {}
    by_key = {r["_k"]: r for r in records}
    for record in records:
        key = record["_k"]
        if key in {dup for _, dup, _ in duplicate_pairs}:
            continue
        gifts_by_key[key] = _make_gifts(rng, record)
        attendance_by_key[key] = _make_attendance(rng, record, events)
    for source_key, dup_key, _ in duplicate_pairs:
        gifts_by_key[source_key], gifts_by_key[dup_key] = _split(
            rng, gifts_by_key[source_key], partial(_make_gifts, rng, by_key[dup_key], force=True)
        )
        attendance_by_key[source_key], attendance_by_key[dup_key] = _split(
            rng, attendance_by_key[source_key], list
        )

    # Shuffle so duplicates are not conveniently at the end, then assign ids 1..N.
    rng.shuffle(records)
    id_of = {r["_k"]: i for i, r in enumerate(records, start=1)}
    alumni = []
    for record in records:
        row = {k: v for k, v in record.items() if k != "_k"}
        row["id"] = id_of[record["_k"]]
        alumni.append(row)

    gifts = []
    for key in sorted(gifts_by_key):
        for gift in sorted(gifts_by_key[key], key=lambda g: (g["gift_date"], g["amount_cents"])):
            gifts.append({**gift, "alumni_id": id_of[key]})
    for gift_id, gift in enumerate(gifts, start=1):
        gift["id"] = gift_id

    attendance = sorted(
        (
            {"event_id": event_id, "alumni_id": id_of[key], "attended": True}
            for key, event_ids in attendance_by_key.items()
            for event_id in event_ids
        ),
        key=lambda a: (a["event_id"], a["alumni_id"]),
    )

    dataset = Dataset(
        staff_users=staff,
        alumni=sorted(alumni, key=lambda a: a["id"]),
        gifts=gifts,
        events=events,
        event_attendance=attendance,
        duplicate_truth=sorted(
            (
                {
                    "original_id": id_of[a],
                    "duplicate_id": id_of[b],
                    "kinds": "|".join(kinds),
                }
                for a, b, kinds in duplicate_pairs
            ),
            key=lambda d: d["duplicate_id"],
        ),
        lookalike_truth=sorted(
            (
                {"id_a": min(id_of[a], id_of[b]), "id_b": max(id_of[a], id_of[b])}
                for a, b in lookalike_pairs
            ),
            key=lambda d: d["id_a"],
        ),
        parameters={
            "seed": seed,
            "alumni_count": alumni_count,
            "duplicate_rate": duplicate_rate,
            "lookalike_rate": lookalike_rate,
        },
    )
    # Its own random stream, last, so everything above is unchanged by it.
    dataset.pledges = add_details(dataset.alumni, gifts, dataset.duplicate_truth, seed)
    return dataset


# ---------------------------------------------------------------- staff and people


def _make_staff(rng: random.Random, fake: Faker) -> list[dict]:
    staff = []
    for role, count in STAFF:
        for _ in range(count):
            name = fake.name()
            slug = re.sub(r"[^a-z]+", ".", name.lower()).strip(".")
            staff.append(
                {
                    "id": len(staff) + 1,
                    "email": f"{slug}.{len(staff) + 1}@staff.example.org",
                    "full_name": name,
                    "role": role,
                    "is_active": True,
                }
            )
    # The director is written out by hand and appended last, so adding her uses
    # no random numbers and every other generated row stays exactly as it was
    # (the golden question set depends on them). Decision 0022.
    staff.append(
        {
            "id": len(staff) + 1,
            "email": f"elena.brooks.{len(staff) + 1}@staff.example.org",
            "full_name": "Elena Brooks",
            "role": "director",
            "is_active": True,
        }
    )
    return staff


def _make_person(
    rng: random.Random, fake: Faker, key: int, officer_ids: list[int], used_emails: set[str]
) -> dict:
    if rng.random() < 0.35:
        first = rng.choice(sorted(NICKNAMES))
    else:
        first = fake.first_name()
    last = fake.last_name()
    class_year = rng.choices(
        range(1960, 2026), weights=[1 + (y - 1960) / 8 for y in range(1960, 2026)]
    )[0]
    school, degrees = rng.choices(SCHOOLS, weights=SCHOOL_WEIGHTS)[0]
    deceased_odds = 0.12 if class_year <= 1985 else 0.01
    status_roll = rng.random()
    if status_roll < deceased_odds:
        status = "deceased"
    elif status_roll > 0.97:
        status = "do_not_contact"
    else:
        status = "active"
    return {
        "_k": key,
        "first_name": first,
        "last_name": last,
        "preferred_name": None,
        "former_last_name": fake.last_name() if rng.random() < 0.04 else None,
        "email": _unique_email(rng, first, last, used_emails),
        "phone": _phone(rng),
        **_address(fake),
        "country": "US",
        "class_year": class_year,
        "school": school,
        "degree": rng.choice(degrees),
        "status": status,
        "assigned_officer_id": rng.choice(officer_ids)
        if rng.random() < OFFICER_ASSIGNED_RATE
        else None,
    }


def _address(fake: Faker) -> dict:
    return {
        "address_line1": fake.street_address(),
        "city": fake.city(),
        "state": fake.state_abbr(),
        "postal_code": fake.postcode(),
    }


def _phone(rng: random.Random) -> str:
    # 555-0100 to 555-0199 is reserved for fictional use.
    return f"({rng.choice(AREA_CODES)}) 555-01{rng.randint(0, 99):02d}"


def _unique_email(rng: random.Random, first: str, last: str, used: set[str]) -> str:
    f = re.sub(r"[^a-z]", "", first.lower())
    l_ = re.sub(r"[^a-z]", "", last.lower())
    patterns = [f"{f}.{l_}", f"{f[:1]}{l_}", f"{f}{l_}", f"{l_}.{f}"]
    base = rng.choice(patterns)
    domain = rng.choice(EMAIL_DOMAINS)
    email, n = f"{base}@{domain}", 1
    while email in used:
        n += 1
        email = f"{base}{n}@{domain}"
    used.add(email)
    return email


# ------------------------------------------------------------ duplicates and lookalikes


def _typo(rng: random.Random, text: str) -> str:
    for _ in range(5):
        i = rng.randrange(1, len(text) - 1)
        op = rng.choice(["swap", "drop", "double"])
        if op == "swap":
            result = text[:i] + text[i + 1] + text[i] + text[i + 2 :]
        elif op == "drop":
            result = text[:i] + text[i + 1 :]
        else:
            result = text[:i] + text[i] + text[i:]
        if result != text:
            return result
    return text[:-1]


def _make_duplicate(
    rng: random.Random, fake: Faker, original: dict, key: int, used_emails: set[str]
) -> tuple[dict, list[str]]:
    applicable = [
        k
        for k in DUPLICATE_KINDS
        if not (k == "nickname" and original["first_name"] not in NICKNAMES)
        and not (k == "typo" and len(original["last_name"]) < 4)
    ]
    kinds = rng.sample(applicable, rng.choice([1, 1, 2, 2, 3]))
    kinds = sorted(kinds, key=DUPLICATE_KINDS.index)

    variant = {**original, "_k": key, "assigned_officer_id": None}
    for kind in kinds:
        if kind == "nickname":
            variant["first_name"] = rng.choice(NICKNAMES[original["first_name"]])
        elif kind == "typo":
            variant["last_name"] = _typo(rng, original["last_name"])
        elif kind == "email_change":
            variant["email"] = _unique_email(
                rng, variant["first_name"], variant["last_name"], used_emails
            )
        elif kind == "moved":
            variant.update(_address(fake))
            variant["phone"] = _phone(rng)
        elif kind == "name_change":
            variant["last_name"] = fake.last_name()
            variant["former_last_name"] = original["last_name"]
        elif kind == "missing_fields":
            variant["email"] = None
            variant["phone"] = None
    return variant, kinds


def _make_lookalike(
    rng: random.Random,
    fake: Faker,
    other: dict,
    key: int,
    officer_ids: list[int],
    used_emails: set[str],
) -> dict:
    """A different person with the same first and last name, to catch over-merging."""
    person = _make_person(rng, fake, key, officer_ids, used_emails)
    person["first_name"] = other["first_name"]
    person["last_name"] = other["last_name"]
    person["email"] = _unique_email(rng, person["first_name"], person["last_name"], used_emails)
    while abs(person["class_year"] - other["class_year"]) < 5 or person["city"] == other["city"]:
        person["class_year"] = rng.randint(1960, 2025)
        person["city"] = fake.city()
    return person


# ---------------------------------------------------------------- gifts and events


def _make_gifts(rng: random.Random, person: dict, force: bool = False) -> list[dict]:
    if not force and rng.random() >= DONOR_RATE:
        return []
    start = max(FIRST_GIFT_DATE, date(person["class_year"], 6, 1))
    end = DECEASED_GIFT_CUTOFF if person["status"] == "deceased" else REFERENCE_DATE
    if start >= end:
        return []
    count = min(15, 1 + int(rng.expovariate(0.45)))
    tier = rng.choices(range(len(GIFT_TIERS_DOLLARS)), weights=GIFT_TIER_WEIGHTS)[0]
    span = (end - start).days
    gifts = []
    for _ in range(count):
        this_tier = min(max(tier + rng.choice([-1, 0, 0, 0, 1]), 0), len(GIFT_TIERS_DOLLARS) - 1)
        gifts.append(
            {
                "amount_cents": GIFT_TIERS_DOLLARS[this_tier] * 100,
                "gift_date": start + timedelta(days=rng.randint(0, span)),
                "fund": rng.choices(FUNDS, weights=FUND_WEIGHTS)[0],
                "appeal": rng.choice(APPEALS),
            }
        )
    return gifts


def _make_events(rng: random.Random) -> list[dict]:
    span = (REFERENCE_DATE - EVENT_START).days
    events = []
    for i in range(1, EVENT_COUNT + 1):
        kind = rng.choice(EVENT_TYPES)
        when = EVENT_START + timedelta(days=rng.randint(0, span))
        events.append(
            {
                "id": i,
                "name": f"{when.year} {kind}",
                "event_type": kind,
                "event_date": when,
                "location": rng.choice(EVENT_CITIES),
            }
        )
    events.sort(key=lambda e: (e["event_date"], e["id"]))
    for i, event in enumerate(events, start=1):
        event["id"] = i
    return events


def _make_attendance(rng: random.Random, person: dict, events: list[dict]) -> list[int]:
    if person["status"] != "active" or rng.random() >= ATTENDEE_RATE:
        return []
    return sorted(rng.sample([e["id"] for e in events], rng.randint(1, 4)))


def _split(rng: random.Random, items: list, make_new) -> tuple[list, list]:
    """Split one person's gifts (or attendance) across two duplicate records."""
    if not items:
        return [], (make_new() if rng.random() < 0.4 else [])
    return items[::2], items[1::2]
