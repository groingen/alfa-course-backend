import importlib
import logging
from dataclasses import dataclass

from app.core.config import Settings
from app.models.schemas import BrowseResponse, EngineMode
from app.services.base_engine import BaseRecommendationEngine
from app.services.mock_engine import MockEngine

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadedEngine:
    engine: BaseRecommendationEngine
    mode: EngineMode
    data_loaded: bool


def get_engine(settings: Settings) -> LoadedEngine:
    required = ("unified_catalog_clean.csv", "embeddings.npy")
    files_present = all((settings.data_dir / name).is_file() for name in required)
    try:
        if not files_present:
            raise FileNotFoundError("Required ML assets are missing")
        module = importlib.import_module("app.services.recsys")
        engine = module.RecommendationEngine(data_dir=str(settings.data_dir))
        for method in ("get_recommendations", "get_baseline", "get_browse"):
            if not callable(getattr(engine, method, None)):
                raise TypeError(f"ML engine is missing {method}")
        BrowseResponse.model_validate(engine.get_browse())
        return LoadedEngine(engine=engine, mode="ml_production", data_loaded=True)
    except Exception as exc:
        if settings.require_ml:
            raise RuntimeError("REQUIRE_ML=true but ML initialization failed") from exc
        # Startup fallback is intentional; inference errors must not silently switch engines.
        logger.warning("ML unavailable; activating mock (error_type=%s)", type(exc).__name__)
        return LoadedEngine(engine=MockEngine(), mode="mock", data_loaded=False)
