import logging
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.engine_loader import ML_ASSETS, get_engine
from app.services.mock_engine import MockEngine


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(_env_file=None, data_dir=tmp_path))) as client:
        yield client


@pytest.mark.parametrize("need", [None, "route", "quick_answer", "tool", "learn", "unspecified"])
@pytest.mark.parametrize("level", ["idea", "launch", "growth", "unknown"])
def test_recommendation_contract(client, need, level):
    payload = {"need": need, "user_level": level, "industry": "horeca", "cluster": "money"}
    response = client.post("/api/recommendations", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert len(data["block_1"]) == 5 and len(data["block_2"]) == 3
    assert len({card["item_id"] for card in data["block_1"] + data["block_2"]}) == 8
    assert sum(card["is_paid"] for card in data["block_2"]) == 1
    assert all("horeca" in card["why_recommended"] and card["next_step"] for card in data["block_1"])
    assert need == "learn" or data["block_1"][0]["is_paid"] is False
    assert data["mode"] == "recommendations"
    assert data["telemetry"]["mode"] == "mock" and data["telemetry"]["latency_ms"] >= 0
    again = client.post("/api/recommendations", json=payload).json()
    assert data["block_1"] == again["block_1"]


def test_cold_start_and_browse(client):
    for profile in ({"is_skipped": True}, {}, {"need": "browse"}, {"need": "route", "is_skipped": True}):
        response = client.post("/api/recommendations", json=profile)
        assert response.status_code == 200 and response.json() == client.get("/api/browse").json()
        assert response.json()["mode"] == "browse" and "block_1" not in response.json()
    browse = client.get("/api/browse").json()
    assert len(browse["layer_4_navigation"]) == 8
    assert [card["item_type"] for card in browse["layer_2_showcase"][:3]] == ["article", "podcast", "webinar"]
    assert all(card["item_type"] == "course" for card in browse["layer_3_courses"])
    assert len({card["item_id"] for card in browse["layer_3_courses"]}) == len(browse["layer_3_courses"])
    assert {card["item_type"] for card in browse["layer_2_showcase"]} <= {"article", "podcast", "webinar"}
    assert client.post("/api/recommendations", json={"industry": "horeca"}).status_code == 200  # Q3 only


@pytest.mark.parametrize("payload", [{"need": "bad"}, {"user_level": "expert"}, {"industry": " "}, {"industry": "HoReCa"},
                                          {"cluster": "finance_taxes"}, {"first_click_item_id": ""},
                                          {"is_skipped": "true"}, {"unexpected": 1}, {"cluster": "x" * 201}])
def test_invalid_profiles(client, payload):
    assert client.post("/api/recommendations", json=payload).status_code == 422


@pytest.mark.parametrize("payload", [{"query_topic": " "}, {"query_topic": "налоги", "top_k": 0},
                                          {"query_topic": "налоги", "top_k": 21},
                                          {"query_topic": "налоги", "top_k": True}])
def test_invalid_baseline(client, payload):
    assert client.post("/api/recommendations/baseline", json=payload).status_code == 422


def test_baseline(client):
    data = client.post("/api/recommendations/baseline", json={"query_topic": "налоги", "top_k": 2}).json()
    assert len(data) == 2 and all("налоги" in card["title"].lower() for card in data)
    assert client.post("/api/recommendations/baseline", json={"query_topic": "xyznotfound"}).json() == []


def test_health_cors_openapi(client):
    health = client.get("/health").json()
    assert health == {"status": "healthy", "engine_mode": "mock", "data_loaded": False, "catalog_loaded": False,
                      "catalog_items": 0, "degraded": health["degraded"]}
    assert health["degraded"][0].startswith("mock_engine") and "missing_assets" in health["degraded"][1]
    headers = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "content-type"}
    response = client.options("/api/recommendations", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"
    headers["Origin"] = "https://untrusted.example"
    assert client.options("/api/recommendations", headers=headers).status_code == 400
    assert set(client.get("/openapi.json").json()["paths"]) == {
        "/api/recommendations", "/api/recommendations/baseline", "/api/browse", "/health"}


def test_ml_loader_and_failures(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, data_dir=tmp_path)
    assert get_engine(settings).mode == "mock"
    for name in ML_ASSETS:
        (tmp_path / name).touch()
    assert get_engine(settings).mode == "mock"

    class TestML(MockEngine):
        def __init__(self, data_dir):
            assert data_dir == str(tmp_path)

    monkeypatch.setitem(sys.modules, "app.services.recsys", SimpleNamespace(RecommendationEngine=TestML))
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").json()["engine_mode"] == "ml_production"
        assert client.get("/health").json()["data_loaded"] is True
        assert client.post("/api/recommendations", json={"need": "route"}).json()["telemetry"]["mode"] == "ml_production"

    class BrokenML:
        def __init__(self, data_dir):
            raise RuntimeError("broken weights")

    monkeypatch.setitem(sys.modules, "app.services.recsys", SimpleNamespace(RecommendationEngine=BrokenML))
    assert get_engine(settings).mode == "mock"


def test_ml_invalid_results_are_not_mocked(client):
    class BrokenEngine(MockEngine):
        def get_recommendations(self, profile):
            result = super().get_recommendations(profile)
            return {**result.model_dump(), "block_1": [*result.block_1, result.block_1[0]]}

    from dataclasses import replace

    client.app.state.loaded = replace(client.app.state.loaded, engine=BrokenEngine())
    response = client.post("/api/recommendations", json={"need": "route"}, headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 500 and response.json() == {"detail": "Internal server error"}
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_require_ml_stops_startup(tmp_path):
    with pytest.raises(RuntimeError, match="REQUIRE_ML"):
        with TestClient(create_app(Settings(_env_file=None, data_dir=tmp_path, require_ml=True))):
            pytest.fail("Startup should have failed")


def test_runtime_error_retains_cors(client):
    from dataclasses import replace

    class FailingEngine(MockEngine):
        def get_browse(self):
            raise RuntimeError("private internal details")

    client.app.state.loaded = replace(client.app.state.loaded, engine=FailingEngine())
    response = client.get("/api/browse", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_telemetry_does_not_log_profile(client, caplog):
    with caplog.at_level(logging.INFO, logger="alfa.telemetry"):
        assert client.post("/api/recommendations", json={"need": "route", "industry": "horeca"}).status_code == 200
    assert "horeca" not in caplog.text and "route" not in caplog.text
    assert '"latency_ms"' in caplog.text
