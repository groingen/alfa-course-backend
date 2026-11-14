import pytest

from app.services import taxonomy
from app.services.rules import (combine_stage_fit, content_level, default_level, industry_fit,
                                passes_known_level_gate, raise_level)

ALL = frozenset({"idea", "launch", "growth"})


def test_taxonomy_is_complete():
    assert len(taxonomy.TOPICS) == 32 and len(taxonomy.TAGS) == 35
    assert len(taxonomy.CLUSTERS) == 8 and len(taxonomy.INDUSTRIES) == 12
    assert {cluster for _, _, cluster, _ in taxonomy.TAGS} == set(taxonomy.CLUSTERS)
    assert {cluster for _, _, cluster, _ in taxonomy.TOPICS} == set(taxonomy.CLUSTERS) | {taxonomy.OTHER}
    levels = lambda table: [sum(level == f"L{n}" for *_, level in table) for n in (1, 2, 3, 4)]
    assert levels(taxonomy.TOPICS) == [4, 10, 13, 5] and levels(taxonomy.TAGS) == [5, 7, 15, 8]
    for _, adjacent in taxonomy.INDUSTRIES.values():
        assert set(adjacent) <= set(taxonomy.INDUSTRIES)
    # Same name, different entity type, different level.
    assert taxonomy.ENTITY_STAGES[("topic", "Team management")] == {"launch", "growth"}
    assert taxonomy.ENTITY_STAGES[("tag", "Team management")] == {"growth"}


@pytest.mark.parametrize("cluster,expected", [
    ("launch_start", ("idea", "q2_cluster")), ("strategy", ("growth", "q2_cluster")),
    ("money", ("unknown", "default_unknown")), ("unknown", ("unknown", "default_unknown")),
    (None, ("unknown", "default_unknown"))])
def test_default_level(cluster, expected):
    assert default_level(cluster) == expected


@pytest.mark.parametrize("current,click,expected", [
    ("unknown", "L1", "idea"), ("unknown", "L3", "launch"), ("unknown", "L4", "growth"),
    ("idea", "L3", "launch"), ("idea", "L4", "growth"), ("launch", "L4", "growth"),
    ("growth", "L1", "growth"), ("growth", "L3", "growth"),  # never lowered
    ("launch", "L1", "launch"), ("idea", "L1", "idea"),
    ("unknown", "L2", "unknown"), ("idea", "L2", "idea"), ("launch", None, "launch")])  # L2 is neutral
def test_first_click_only_raises(current, click, expected):
    assert raise_level(current, click) == expected


def test_content_level_and_gate():
    assert [content_level(frozenset(s)) for s in ({"idea"}, ALL, {"launch", "growth"}, {"growth"})] == \
        ["L1", "L2", "L3", "L4"]
    assert content_level(frozenset({"launch"})) is None
    growth_only, idea_only, later = frozenset({"growth"}), frozenset({"idea"}), frozenset({"launch", "growth"})
    assert passes_known_level_gate("idea", ALL) and passes_known_level_gate("idea", idea_only)
    assert not passes_known_level_gate("idea", growth_only) and not passes_known_level_gate("idea", later)
    assert passes_known_level_gate("launch", later)
    assert not passes_known_level_gate("launch", idea_only) and not passes_known_level_gate("launch", growth_only)
    assert passes_known_level_gate("growth", growth_only) and not passes_known_level_gate("growth", idea_only)


@pytest.mark.parametrize("topic,tags,experienced,expected", [
    ("Taxes", ["Choosing a tax regime"], False, ({"idea"}, False, False)),
    ("Team management", ["Employee motivation"], True, ({"growth"}, False, False)),
    ("Team management", ["Employee motivation"], False, ({"growth"}, False, True)),
    ("Finance and accounting", ["Financial analysis"], False, ({"growth"}, False, True)),
    ("First steps", ["Sales"], True, ({"idea"}, True, True)),
    ("Strategy and business models", ["Sales"], True, ({"growth"}, False, False)),
])
def test_combine_stage_fit_source_examples(topic, tags, experienced, expected):
    assert combine_stage_fit(topic, tags, experienced) == expected


def test_combine_stage_fit_conflicting_source_example():
    # Conflict register item 4: the source table says "all" for this row, while the stated
    # experience cap yields launch/growth. The algorithm is implemented as written; the example
    # is kept distinct and unresolved (see DECISIONS.md).
    assert combine_stage_fit("Services", ["Drafting a contract"], True) == ({"launch", "growth"}, False, False)


def test_industry_fit():
    assert industry_fit(None, frozenset({"horeca"})) == "unknown"
    assert industry_fit("horeca", None) == "unknown"
    assert industry_fit("horeca", frozenset()) == "agnostic"
    assert industry_fit("horeca", frozenset({"horeca", "b2b"})) == "specific"
    assert industry_fit("horeca", frozenset({"retail"})) == "adjacent"
    assert industry_fit("horeca", frozenset({"manufacturing"})) == "agnostic"
