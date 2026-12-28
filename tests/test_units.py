"""Rules that must hold without a database or a model."""
from askpg.search import Hit, fuse
from docs_mcp.privacy import mask
from evals.retrieval import first_right


def hit(name):
    return Hit(id=name, section=name, heading="", body="", score=0)


def test_fusion_rewards_agreement_over_a_single_first_place():
    dense = [hit("only_dense"), hit("both")]
    words = [hit("only_words"), hit("both")]
    assert [h.id for h in fuse([dense, words], 3)][0] == "both"


def test_fusion_keeps_a_chunk_that_only_one_list_found():
    assert "b" in [h.id for h in fuse([[hit("a")], [hit("b")]], 5)]


def test_position_counts_from_one_and_misses_are_none():
    assert first_right([hit("x"), hit("y")], ["y"]) == 2
    assert first_right([hit("x")], ["y"]) is None


def test_personal_data_is_masked():
    text = mask("ana@example.com, CPF 123.456.789-09, from 10.0.0.7, call +55 61 99999-1234")
    assert text == "[EMAIL], CPF [CPF], from [IP], call [PHONE]"


def test_setting_names_and_versions_survive_masking():
    text = "Does PostgreSQL 16.4 honour autovacuum_vacuum_scale_factor = 0.05?"
    assert mask(text) == text
