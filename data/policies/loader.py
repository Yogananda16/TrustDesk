"""Read the policy documents and their headers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

POLICY_DIR = Path(__file__).parent
REQUIRED_FIELDS = ("id", "title", "tier", "source_name", "source_url", "retrieved")

# Draft: which roles may read which tier. Phase 2 will enforce this in the database.
# "admin" stands in for HR in this fictional office; the director reads every tier.
TIER_ROLES = {
    "public": ["student_caller", "gift_officer", "data_steward", "admin", "director"],
    "staff": ["gift_officer", "data_steward", "admin", "director"],
    "hr_only": ["admin", "director"],
}


@dataclass(frozen=True)
class PolicyDocument:
    id: str
    title: str
    tier: str
    source_name: str
    source_url: str
    retrieved: str
    body: str
    path: Path


def parse_document(path: Path) -> PolicyDocument:
    """Parse a file that starts with a `---` header of `key: value` lines."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"{path.name}: missing header")
    header, _, body = text[4:].partition("\n---\n")
    fields = {}
    for line in header.splitlines():
        key, _, value = line.partition(": ")
        fields[key.strip()] = value.strip()
    missing = [f for f in REQUIRED_FIELDS if not fields.get(f)]
    if missing:
        raise ValueError(f"{path.name}: missing header fields {missing}")
    return PolicyDocument(**{f: fields[f] for f in REQUIRED_FIELDS}, body=body.strip(), path=path)


def load_manifest() -> list[dict]:
    return json.loads((POLICY_DIR / "manifest.json").read_text(encoding="utf-8"))["documents"]


def load_policies() -> list[PolicyDocument]:
    return [parse_document(POLICY_DIR / entry["file"]) for entry in load_manifest()]
