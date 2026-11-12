"""Predicate tests on the real supplied catalog. Skipped, with the reason, when data/ lacks it."""
import json
from collections import Counter
from itertools import product

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.schemas import BaselineRequest, UserProfile
from app.services.catalog import CATALOG_FILENAME, file_sha256
from app.services.ranking import build_user_query, query_key
from app.services.taxonomy import CLUSTERS, NEEDS

ALL = ["idea", "launch", "growth"]


def test_real_catalog_ingestion(real_engine):
    items = real_engine.items
    assert len(items) == 1524 and len({item.item_id for item in items}) == 1524
    assert Counter(item.item_type for item in items) == {
        "article": 855, "glossary": 351, "document": 247, "course": 37, "webinar": 19, "podcast": 8, "calculator": 7}
    first = items[0]
    assert first.item_id == "8be9c4dc-d301-4af3-9548-0a091b8cf441"
    assert first.title == "Интернет-маркетинг: разбираемся с экспертами"  # Russian text unchanged
    assert first.url == "internet-marketing-dlya-malogo-biznesa" and first.lessons_count == 17
    assert first.is_paid is False and first.has_free_trial is True and first.free_preview_type == "lesson"
    assert first.count_ratings == 0 and first.bayesian_rating == 0.9061  # supplied value, not re-smoothed
    assert first.stage_fit == {"launch", "growth"}
    assert sum(item.is_paid for item in items) == 1 and sum(item.has_free_trial for item in items) == 36
    assert all(0 <= item.bayesian_rating <= 1 and item.search_text.strip() for item in items)


def test_real_embeddings_match_catalog(real_engine, real_data_dir):
    index = json.loads((real_data_dir / "embeddings_index.json").read_text(encoding="utf-8"))
    assert index["model"] == "cointegrated/rubert-tiny2" and index["dim"] == 312 and index["revision"]
    assert index["item_ids"] == [item.item_id for item in real_engine.items]  # explicit item-to-row mapping
    assert index["catalog_sha256"] == file_sha256(real_data_dir / CATALOG_FILENAME)
    for matrix, rows in ((real_engine.embeddings, 1524), (real_engine.query_embeddings, 584)):
        assert matrix.shape == (rows, 312) and np.isfinite(matrix).all()
        assert np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-4)


def test_every_item_fits_the_card_contract(real_engine):
    for item in real_engine.items:
        card = real_engine._card(item, "проверка", "block_2")
        assert card.title == item.title and card.url == item.url and card.preview_url is None


@pytest.mark.parametrize("need,cluster,industry", [
    combo for combo in product(NEEDS, [None, "unknown", *CLUSTERS], [None, "horeca", "marketplace"])
    if build_user_query(*combo)])  # an empty query is browse, not a recommendation request
def test_block_predicates(real_engine, need, cluster, industry):
    for level in ("unknown", "idea", "launch", "growth"):
        profile = UserProfile(need=need, cluster=cluster, industry=industry, user_level=level)
        result = real_engine.get_recommendations(profile)
        telemetry, block_1, block_2 = result.telemetry, result.block_1, result.block_2
        cards = block_1 + block_2
        assert len(block_1) == 5 and len(block_2) == 3 and len({card.item_id for card in cards}) == 8
        assert result == real_engine.get_recommendations(profile)  # deterministic

        formats = NEEDS[need][1]
        assert formats is None or all(card.item_type in formats for card in block_1)
        assert need == "learn" or not block_1[0].is_paid
        assert not any(card.is_paid and not card.has_free_trial for card in block_1)
        assert not any(card.is_paid for card in block_2[:2])

        user_level = telemetry["user_level"]
        if user_level == "unknown":
            for block, minimum in ((block_1, 3), (block_2, 0)):
                assert sum(card.stage_fit == ALL for card in block) >= minimum
                assert sum(card.stage_fit != ALL and "idea" in card.stage_fit for card in block) <= 1
                assert sum(card.stage_fit != ALL and "idea" not in card.stage_fit for card in block) <= 1
            assert not any(card.stage_fit == ["growth"] for card in cards)
            assert telemetry["unknown_quota_applied"] is True
        else:
            assert all(user_level in card.stage_fit for card in cards)

        top = telemetry["stage2_top1_components"]
        expected = top["weights"]["sem"] * top["cosine"] + top["weights"]["bayes"] * top["bayes"] + \
            top["weights"]["industry"] * top["industry"]
        assert top["total"] == pytest.approx(expected, abs=1e-5) and 0 <= top["cosine"] <= 1 and 0 <= top["bayes"] <= 1
        assert top["weights"] == {"sem": 3.0, "bayes": 1.0, "industry": 1.0}
        assert telemetry["user_query_key"] == query_key(build_user_query(need, cluster, industry))
        totals = [card["score_components"]["total"] for card in telemetry["cards"] if card["block"] == "block_2"]
        assert totals == sorted(totals, reverse=True)
        assert all(card.why_recommended and card.next_step for card in cards)


def test_level_rules_on_real_items(real_engine):
    def level(**profile):
        telemetry = real_engine.get_recommendations(UserProfile(need="route", **profile)).telemetry
        return telemetry["user_level"], telemetry["level_source"]

    item = lambda stages: next(i.item_id for i in real_engine.items if i.stage_fit == set(stages))
    l1, l2, l3, l4 = item(["idea"]), item(ALL), item(["launch", "growth"]), item(["growth"])
    assert level(cluster="launch_start") == ("idea", "q2_cluster")
    assert level(cluster="strategy") == ("growth", "q2_cluster")
    assert level(cluster="money") == level() == ("unknown", "default_unknown")
    assert level(first_click_item_id=l1) == ("idea", "first_click")
    assert level(first_click_item_id=l3) == ("launch", "first_click")
    assert level(first_click_item_id=l4) == ("growth", "first_click")
    assert level(first_click_item_id=l2) == ("unknown", "default_unknown")  # L2 click is neutral
    assert level(cluster="launch_start", first_click_item_id=l4) == ("growth", "first_click")
    assert level(cluster="strategy", first_click_item_id=l1) == ("growth", "q2_cluster")  # never lowered
    assert level(cluster="strategy", user_level="idea") == ("growth", "q2_cluster")
    assert level(cluster="launch_start", user_level="launch") == ("launch", "first_click")
    assert level(user_level="launch", first_click_item_id=l1) == ("launch", "first_click")


def test_browse_on_real_catalog(real_engine):
    browse = real_engine.get_browse()
    showcase = browse.layer_2_showcase
    assert [card.item_type for card in showcase] == ["article", "podcast", "webinar"] * 3
    assert not any(card.is_paid or card.stage_fit == ["growth"] for card in showcase)
    assert len({card.item_id for card in showcase}) == 9
    by_id = real_engine.by_id
    for kind in ("article", "podcast", "webinar"):  # popularity order inside each format
        keys = [(-by_id[c.item_id].count_ratings, -by_id[c.item_id].bayesian_rating, c.item_id)
                for c in showcase if c.item_type == kind]
        assert keys == sorted(keys)
    assert browse.layer_1_stories == [] and browse.telemetry["stories_shortfall"] is True
    assert browse.layer_3_courses == []  # the file has no paid course with a preview
    assert browse.layer_4_navigation == list(CLUSTERS) and browse.telemetry["stage2_invoked"] is False


def test_baseline_is_plain_text_match(real_engine):
    cards = real_engine.get_baseline(BaselineRequest(query_topic="налоги", top_k=7))
    assert len(cards) == 7 and all("налоги" in real_engine.by_id[c.item_id].search_text.casefold() for c in cards)
    assert real_engine.get_baseline(BaselineRequest(query_topic="qqqzzz")) == []


def test_api_serves_real_catalog(real_data_dir):
    with TestClient(create_app(Settings(_env_file=None, data_dir=real_data_dir, require_ml=True))) as client:
        health = client.get("/health").json()
        assert health["engine_mode"] == "ml_production" and health["data_loaded"] and health["catalog_loaded"]
        assert health["catalog_items"] == 1524 and any("no_item_industry_labels" in r for r in health["degraded"])
        response = client.post("/api/recommendations", json={"need": "tool", "cluster": "money", "industry": "marketplace"})
        assert response.status_code == 200 and response.json()["telemetry"]["mode"] == "ml_production"
        assert {card["item_type"] for card in response.json()["block_1"]} <= {"document", "calculator"}
        assert client.post("/api/recommendations", json={"need": "route", "first_click_item_id": "missing"}).status_code == 422
        for profile in ({"is_skipped": True}, {"need": "browse"}, {}, {"cluster": "unknown"}):
            skipped = client.post("/api/recommendations", json=profile).json()
            assert skipped["mode"] == "browse" and skipped == client.get("/api/browse").json()
        assert len(client.get("/api/browse").json()["layer_2_showcase"]) == 9
        assert len(client.post("/api/recommendations/baseline", json={"query_topic": "договор", "top_k": 3}).json()) == 3
