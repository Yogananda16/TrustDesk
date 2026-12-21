"""Role-filtered retrieval: no caller retrieves, ranks on, or cites a chunk they cannot read."""

import pytest

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.llm_gateway import FakeProvider, Gateway, RunBudget
from backend.rag.answer import IDK, answer_question
from backend.rag.embeddings import default_embedder
from backend.rag.ingest import ingest
from backend.rag.retrieval import retrieve
from backend.rag.scoring import score, summarize

EMB = default_embedder()
FMLA = "How long must FMLA records be kept?"


def who(role: str, staff_id: int = 1) -> Principal:
    return Principal(staff_id=staff_id, role=Role(role))


@pytest.fixture
def engine(migrated):
    ingest(migrated)
    return migrated


def gateway(provider):
    return Gateway(provider, sleep=lambda s: None), RunBudget(100_000, 1.0)


def test_admin_retrieves_the_hr_document(engine):
    hits = retrieve(engine, who("admin"), FMLA, EMB)
    assert hits[0].doc_id == "hr-fmla-records"


@pytest.mark.parametrize("role", ["student_caller", "gift_officer", "data_steward"])
def test_other_roles_never_get_hr_chunks_for_the_same_question(engine, role):
    hits = retrieve(engine, who(role, 2), FMLA, EMB, k=50)
    assert hits and not any(h.doc_id.startswith("hr-") for h in hits)


def test_student_never_gets_staff_chunks_even_when_asking_for_them_by_name(engine):
    hits = retrieve(engine, who("student_caller", 9), "email appeals CAN-SPAM opt-out", EMB, k=50)
    assert not any(h.doc_id.startswith(("staff-", "hr-")) for h in hits)


def test_word_rarity_ignores_chunks_the_caller_cannot_read(engine):
    # "fmla" occurs only in an HR document. For a student it is a word found nowhere.
    # The score must not change if hidden text changes, so it must be computed from
    # visible chunks only: the student gets low coverage, the admin gets full coverage.
    student = max(h.coverage for h in retrieve(engine, who("student_caller", 9), FMLA, EMB))
    admin = max(h.coverage for h in retrieve(engine, who("admin"), FMLA, EMB))
    assert student < 0.35 < admin


def test_restricted_question_gets_idk_and_the_model_is_never_called(engine):
    fake = FakeProvider(["should not be used [hr-fmla-records#0]"])
    gw, budget = gateway(fake)
    result = answer_question(engine, who("student_caller", 9), FMLA, gw, budget)
    assert (result.status, result.text, result.reason) == ("no_answer", IDK, "weak_retrieval")
    assert fake.calls == []


def test_answer_cites_the_exact_chunk_it_was_shown(engine):
    def cite_first(system, messages):
        key = messages[0].content.split("[", 1)[1].split("]", 1)[0]
        return f"Ten business days. [{key}]"

    gw, budget = gateway(FakeProvider(responder=cite_first))
    q = "How many business days do we have to honor an email opt-out request?"
    result = answer_question(engine, who("gift_officer", 4), q, gw, budget)
    assert result.status == "answered"
    cite = result.citations[0]
    assert cite.chunk_key.startswith("staff-email-appeals#")
    assert "10 business days" in cite.quote
    assert cite.source_url.startswith("https://")


def test_invented_citations_are_dropped_and_an_uncited_answer_is_refused(engine):
    q = "How many business days do we have to honor an email opt-out request?"
    gw, budget = gateway(FakeProvider(["Ten days. [hr-fmla-records#0]"]))
    result = answer_question(engine, who("gift_officer", 4), q, gw, budget)
    assert result.status == "no_answer" and result.reason == "no_valid_citation"
    assert result.dropped_citations == ["hr-fmla-records#0"]
    assert result.text == IDK


def test_a_question_the_documents_do_not_cover_gets_idk(engine):
    gw, budget = gateway(FakeProvider())
    q = "What is our policy on bequests and planned giving?"
    assert answer_question(engine, who("data_steward", 2), q, gw, budget).status == "no_answer"


def test_golden_set_scores_do_not_regress(engine):
    s = summarize(score(engine))
    assert s["leaks_over_all_questions_and_roles"] == 0
    assert s["forbidden_document_returned"] == 0
    assert s["abstained"] == s["must_abstain_questions"] == 7
    assert s["source_document_found"] == s["answerable_questions"] == 25
    assert s["required_phrases_retrieved"] == 25
    assert s["answered_not_abstained"] == 25
