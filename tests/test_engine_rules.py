"""Edge cases on synthetic rows with hand-set cosines. Fixtures are not catalog content."""
from collections import Counter

import pytest

from app.models.schemas import UserProfile
from app.services.recsys import RecommendationEngine

from .conftest import synthetic_row as row

LATER = "['launch', 'growth']"


def ids(cards):
    return [card.item_id for card in cards]


def fillers(count, start=0.3):
    return [row(f"f{i}", cosine=start - i * 0.01) for i in range(count)]


def test_stage_gate_for_each_level(build_engine):
    rows = [row("idea", cosine=0.9, stage_fit="['idea']"), row("later", cosine=0.8, stage_fit=LATER),
            row("growth", cosine=0.7, stage_fit="['growth']"), *fillers(8)]
    engine = build_engine(rows)

    def shown(level):
        result = engine.get_recommendations(UserProfile(need="route", user_level=level))
        return set(ids(result.block_1 + result.block_2)) & {"idea", "later", "growth"}

    assert shown("idea") == {"idea"}
    assert shown("launch") == {"later"}
    assert shown("growth") == {"later", "growth"}
    assert shown("unknown") == {"idea", "later"}  # growth-only content stays hidden from unknown


def test_unknown_quota_caps_and_forced_flag(build_engine):
    rows = [row("i1", cosine=0.99, stage_fit="['idea']"), row("i2", cosine=0.98, stage_fit="['idea']"),
            row("l1", cosine=0.97, stage_fit=LATER), row("l2", cosine=0.96, stage_fit=LATER), *fillers(8)]
    result = build_engine(rows).get_recommendations(UserProfile(need="route"))
    assert ids(result.block_1) == ["i1", "l1", "f0", "f1", "f2"]  # one idea, one launch/growth, three all
    assert result.telemetry["quota_forced"] is True and result.telemetry["quota_reduced"] is False
    assert ids(result.block_2) == ["i2", "l2", "f3"]  # block 2: caps only
    known = build_engine(rows).get_recommendations(UserProfile(need="route", user_level="launch"))
    assert ids(known.block_1)[:2] == ["l1", "l2"] and known.telemetry["unknown_quota_applied"] is False


def test_unknown_quota_reduced_when_too_few_all(build_engine):
    rows = [row(f"l{i}", cosine=0.9 - i * 0.01, stage_fit=LATER) for i in range(9)] + fillers(2)
    result = build_engine(rows).get_recommendations(UserProfile(need="route"))
    assert Counter(card.stage_fit == ["idea", "launch", "growth"] for card in result.block_1)[True] == 2
    assert len(result.block_1) == 5 and result.telemetry["quota_reduced"] is True


def test_no_quota_flags_when_top_five_already_fit(build_engine):
    result = build_engine(fillers(9)).get_recommendations(UserProfile(need="route"))
    assert result.telemetry["quota_forced"] is False and result.telemetry["quota_reduced"] is False


def test_paid_with_preview_never_first_unless_learn(build_engine):
    paid = dict(item_type="course", is_paid="True", has_free_trial="True", free_preview_type="lesson")
    rows = [row("trial", cosine=0.99, **paid), row("free-course", "course", cosine=0.5),
            *[row(f"w{i}", "webinar", cosine=0.4 - i * 0.01) for i in range(8)]]
    engine = build_engine(rows)
    result = engine.get_recommendations(UserProfile(cluster="team"))  # need = unspecified
    assert ids(result.block_1)[:2] == ["free-course", "trial"] and result.telemetry["paid_first_swapped"] is True
    card = result.block_1[1]
    assert (card.label, card.next_step, card.secondary_action) == (
        "Попробовать бесплатно", "Попробовать бесплатный урок", "О курсе")
    learn = engine.get_recommendations(UserProfile(need="learn"))
    assert ids(learn.block_1)[0] == "trial" and learn.telemetry["paid_first_swapped"] is False


def test_paid_without_preview_is_block_2_only(build_engine):
    rows = [row("paid", "course", cosine=0.99, is_paid="True"),
            *[row(f"c{i}", "course", cosine=0.5 - i * 0.01) for i in range(9)]]
    engine = build_engine(rows)
    for need, flagged in (("learn", False), ("unspecified", True)):
        result = engine.get_recommendations(UserProfile(need=need, cluster="team"))
        assert "paid" not in ids(result.block_1) and result.telemetry["no_free_first"] is flagged
        # No item-to-cluster relations exist, so no paid course is cluster-relevant: third free item.
        assert "paid" not in ids(result.block_2)
        assert result.telemetry["paid_slot"] == "third_free_item_no_relevant_paid_course"


def test_tiebreak_is_rating_count_then_item_id(build_engine):
    rows = [row("b"), row("a"), row("c", ratings_count="5"), *fillers(6)]
    result = build_engine(rows).get_recommendations(UserProfile(need="route"))
    assert ids(result.block_1)[:3] == ["c", "a", "b"]


def test_need_format_filter_and_cross_block_uniqueness(build_engine):
    rows = [row("doc", "document", cosine=0.2), row("calc", "calculator", cosine=0.1),
            *[row(f"d{i}", "document", cosine=0.3 + i * 0.01) for i in range(3)], *fillers(5, start=0.9)]
    result = build_engine(rows).get_recommendations(UserProfile(need="tool"))
    assert set(ids(result.block_1)) == {"doc", "calc", "d0", "d1", "d2"}  # articles rank higher but are filtered
    assert ids(result.block_2) == ["f0", "f1", "f2"]


def test_take_fills_from_skipped_only_when_short():
    from app.services.catalog import ALL_STAGES, CatalogItem
    from app.services.recsys import Candidate

    def candidate(name, bucket):
        item = CatalogItem(name, "article", name, "", name, None, 1, False, False, None, 0, 0.5, name, None, ALL_STAGES)
        return Candidate(item, "C", bucket, "unknown", {"total": 0})

    pool = [candidate("i1", "idea"), candidate("i2", "idea"), candidate("a1", "all")]
    picks, flags = RecommendationEngine._take(pool, 3, unknown=True, min_all=0)
    assert [c.item.item_id for c in picks] == ["i1", "a1", "i2"] and flags["quota_reduced"] is True
    picks, flags = RecommendationEngine._take(pool, 2, unknown=True, min_all=0)
    assert [c.item.item_id for c in picks] == ["i1", "a1"] and flags == {
        "unknown_quota_applied": True, "quota_forced": True, "quota_reduced": False}
    picks, flags = RecommendationEngine._take(pool, 2, unknown=False, min_all=0)
    assert [c.item.item_id for c in picks] == ["i1", "i2"] and not any(flags.values())


def test_mismatched_embeddings_are_rejected(build_engine, tmp_path):
    build_engine(fillers(9))
    (tmp_path / "unified_catalog_clean.csv").write_text(
        (tmp_path / "unified_catalog_clean.csv").read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="do not belong"):
        RecommendationEngine(str(tmp_path))
