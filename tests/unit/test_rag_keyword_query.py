from backend.rag.retrieval import keyword_query


def test_keyword_query_is_an_or_of_content_words():
    assert (
        keyword_query("How long must FMLA records be kept?")
        == "'fmla' | 'kept' | 'long' | 'must' | 'record'"
    )


def test_query_syntax_in_a_question_is_neutralised():
    q = keyword_query("x' | !(y) & z:* ; DROP TABLE policy_chunks --")
    assert all(c not in q.replace("'", "").replace(" | ", "") for c in "!()&:*;")


def test_question_with_no_content_words_gives_an_empty_query():
    assert keyword_query("what is the?") == ""
