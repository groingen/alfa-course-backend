"""The public API against the updated, real ML artifacts (no synthetic cards)."""
import os
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.schemas import UserProfile
from app.services.package_engine import PackageEngine


@pytest.fixture(scope="module")
def engine():
    return PackageEngine(Settings(_env_file=None, data_dir=Path("data"),
                                  load_transformer=os.getenv("TEST_SEMANTIC") == "1"))


@pytest.fixture(scope="module")
def client():
    settings = Settings(_env_file=None, data_dir=Path("data"), require_ml=False,
                        load_transformer=os.getenv("TEST_SEMANTIC") == "1")
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.mark.parametrize("profile", [
    {"need": "route", "cluster": "launch_start", "industry": "horeca"},
    {"need": "tool", "cluster": "money", "industry": "marketplace"},
    {"need": "learn", "cluster": "team", "industry": "services"},
    {"need": "route"}, {"cluster": "team"},
    {"need": "quick_answer", "cluster": "unknown", "industry": "marketplace"},
    {"cluster": "marketing_sales"}, {"cluster": "processes"},
])
def test_real_profiles(client, engine, profile):
    response = client.post("/api/recommendations", json=profile)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["mode"] == "recommendations"
    assert 0 < len(result["block_1"]) <= 5 and len(result["block_2"]) <= 3
    cards = result["block_1"] + result["block_2"]
    assert len({c["item_id"] for c in cards}) == len(cards)
    real_ids = set(engine.raw.catalog.item_id)
    for c in cards:
        assert c["item_id"] in real_ids and not c["item_id"].startswith("demo-")
        assert c["preview_url"] is None
        assert c["url"] is None or c["url"].startswith("https://kurs.alfabank.ru/")
        assert c["free"] == "free" or c["is_paid"]
    assert all(not c["is_paid"] for c in result["block_1"] + result["block_2"])
    assert result["telemetry"]["synthetic"] is False


def test_empty_source_duration_is_optional(engine):
    row = engine.raw.get_recommendations({"need": "route"})["block_1"][0]
    item = engine.raw.source_metadata[row["item_id"]]
    original = item.get("duration")
    try:
        for empty in ("", "   ", None):
            item["duration"] = empty
            assert engine._card(row).duration is None
    finally:
        item["duration"] = original


def test_skipped_need_finance_b2b_launch(client):
    response = client.post("/api/recommendations", json={
        "cluster": "money", "industry": "b2b", "user_level": "launch"})
    assert response.status_code == 200, response.text


def test_browse_and_baseline(client, engine):
    response = client.post("/api/recommendations", json={"is_skipped": True}).json()
    assert response["mode"] == "browse" and len(response["layer_2_showcase"]) == 9
    assert response["layer_1_stories"]
    courses = response["layer_3_courses"]
    assert len(courses) == 37
    assert {c["item_id"] for c in courses} == set(engine.raw.catalog.loc[
        engine.raw.catalog["item_type"] == "course", "item_id"])
    assert sum(c["free"] == "free" for c in courses) == 32
    assert sum(c["free"] == "by subscription" for c in courses) == 4
    assert sum(c["free"] == "paid" for c in courses) == 1
    assert any(c["title"] == "Азы финансовой грамотности" for c in courses)
    assert len(response["layer_4_navigation"]) == 8
    assert client.get("/api/browse").status_code == 200
    baseline = client.post("/api/recommendations/baseline", json={"query_topic": "налоги"})
    assert baseline.status_code == 200 and baseline.json()
    assert all(c["item_id"] in set(engine.raw.catalog.item_id) for c in baseline.json())


def test_exclusions_and_free_step(client):
    profile = {"need": "tool", "cluster": "money", "industry": "marketplace"}
    before = client.post("/api/recommendations", json=profile).json()
    clicked = before["block_1"][0]["item_id"]
    excluded = before["block_1"][1]["item_id"]
    after = client.post("/api/recommendations", json={**profile, "first_click_item_id": clicked,
                                                     "excluded_ids": [excluded]}).json()
    assert excluded not in {c["item_id"] for c in after["block_1"] + after["block_2"]}
    assert not after["telemetry"]["ladder"]["paid_eligible_after_free_step"]
    assert all(not card["is_paid"] for card in after["block_2"])
    assert all(not c["is_paid"] for c in after["block_2"][:2])
    assert client.post("/api/recommendations", json={**profile, "first_click_item_id": "missing"}).status_code == 422
    assert client.post("/api/recommendations", json={**profile, "completed_free_step": True}).status_code == 422
    remembered = client.post("/api/recommendations", json={**profile, "free_step_item_id": clicked}).json()
    assert remembered["telemetry"]["ladder"]["paid_eligible_after_free_step"]
    assert remembered["block_2"][-1]["is_paid"]
    assert client.post("/api/recommendations", json={**profile, "free_step_item_id": "missing"}).status_code == 422


def test_assets_and_readiness(client, engine):
    assert len(engine.raw.catalog) == 1524
    assert engine.raw.embeddings.shape == (1524, 312)
    assert np.isfinite(engine.raw.embeddings).all()
    health = client.get("/health").json()
    assert health["catalog_items"] == 1524 and health["data_loaded"]
    assert health["engine_mode"] == ("ml_production" if os.getenv("TEST_SEMANTIC") == "1" else "lexical")


def test_urls_reject_untrusted_values(engine):
    for value in ("javascript:alert(1)", "https://evil.example/a", "//evil.example/a", "../secret"):
        assert engine._url(value, "article") is None
    assert engine._url("image.jpg", "article", True) is None


def test_missing_model_cannot_silently_become_mock():
    with pytest.raises(RuntimeError, match="semantic model"):
        with TestClient(create_app(Settings(_env_file=None, require_ml=True, load_transformer=False))):
            pass
