from urllib.parse import urlparse

import pytest

from data.policies.loader import POLICY_DIR, TIER_ROLES, load_manifest, load_policies

# Public sources only: US government sites and a free legal-text mirror of US regulations.
ALLOWED_HOSTS = {"www.irs.gov", "www.ftc.gov", "www.law.cornell.edu"}


@pytest.fixture(scope="module")
def policies():
    return load_policies()


def test_every_manifest_entry_matches_its_file(policies):
    for entry, doc in zip(load_manifest(), policies, strict=True):
        assert entry["id"] == doc.id
        assert entry["tier"] == doc.tier
        assert doc.path.parent.name == doc.tier, "file must sit in its tier's folder"


def test_no_policy_file_is_missing_from_the_manifest():
    on_disk = {p.relative_to(POLICY_DIR).as_posix() for p in POLICY_DIR.glob("*/*.md")}
    listed = {entry["file"] for entry in load_manifest()}
    assert on_disk == listed


def test_ids_are_unique_and_tiers_are_known(policies):
    assert len({d.id for d in policies}) == len(policies)
    assert {d.tier for d in policies} <= set(TIER_ROLES)
    assert {d.tier for d in policies} == set(TIER_ROLES), "every tier should have a document"


def test_every_document_cites_a_real_public_source(policies):
    for doc in policies:
        url = urlparse(doc.source_url)
        assert url.scheme == "https" and url.hostname in ALLOWED_HOSTS, doc.id
        assert doc.body.strip(), doc.id


def test_every_document_says_it_is_not_legal_advice(policies):
    for doc in policies:
        assert "not legal" in doc.body.lower(), doc.id


def test_hr_documents_are_visible_to_fewer_roles_than_public_ones():
    assert set(TIER_ROLES["hr_only"]) < set(TIER_ROLES["staff"]) < set(TIER_ROLES["public"])
    assert "student_caller" not in TIER_ROLES["staff"]
