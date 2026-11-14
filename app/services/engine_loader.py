import importlib
import logging
from dataclasses import dataclass, field

from app.core.config import Settings
from app.models.schemas import BrowseResponse, EngineMode
from app.services.base_engine import BaseRecommendationEngine
from app.services.catalog import CATALOG_FILENAME, CatalogError, load_catalog
from app.services.mock_engine import MockEngine

logger = logging.getLogger(__name__)

ML_ASSETS = (CATALOG_FILENAME, "embeddings.npy", "embeddings_index.json",
             "query_embeddings.npy", "query_embeddings_index.json")


@dataclass(frozen=True)
class LoadedEngine:
    engine: BaseRecommendationEngine
    mode: EngineMode
    data_loaded: bool  # the serving engine runs on the catalog and embeddings
    catalog_loaded: bool = False  # the real catalog file is present and valid, whatever engine serves
    catalog_items: int = 0
    degraded: list[str] = field(default_factory=list)


def _catalog_items(settings: Settings) -> int:
    try:
        return len(load_catalog(settings.data_dir / CATALOG_FILENAME))
    except (OSError, CatalogError, UnicodeDecodeError):
        return 0


def get_engine(settings: Settings) -> LoadedEngine:
    if (settings.data_dir / "embeddings.meta.json").is_file():
        from app.services.package_engine import PackageEngine
        engine = PackageEngine(settings)
        semantic = engine.raw.model is not None
        if settings.require_ml and not semantic:
            raise RuntimeError("REQUIRE_ML=true but the semantic model is unavailable")
        return LoadedEngine(engine=engine, mode="ml_production" if semantic else "lexical",
                            data_loaded=True, catalog_loaded=True, catalog_items=len(engine.raw.catalog),
                            degraded=engine.degraded)
    catalog_items = _catalog_items(settings)
    missing = [name for name in ML_ASSETS if not (settings.data_dir / name).is_file()]
    try:
        if missing:
            raise FileNotFoundError("Required ML assets are missing")
        module = importlib.import_module("app.services.recsys")
        engine = module.RecommendationEngine(data_dir=str(settings.data_dir))
        for method in ("get_recommendations", "get_baseline", "get_browse"):
            if not callable(getattr(engine, method, None)):
                raise TypeError(f"ML engine is missing {method}")
        BrowseResponse.model_validate(engine.get_browse())
        return LoadedEngine(engine=engine, mode="ml_production", data_loaded=True,
                            catalog_loaded=catalog_items > 0, catalog_items=catalog_items,
                            degraded=list(getattr(engine, "degraded", [])))
    except Exception as exc:
        if settings.require_ml:
            raise RuntimeError("REQUIRE_ML=true but ML initialization failed") from exc
        # Startup fallback is intentional; inference errors must not silently switch engines.
        logger.warning("ML unavailable; activating mock (error_type=%s, missing_assets=%s)",
                       type(exc).__name__, missing)
        reason = f"missing_assets: {', '.join(missing)}" if missing else f"ml_init_failed: {type(exc).__name__}"
        return LoadedEngine(engine=MockEngine(), mode="mock", data_loaded=False,
                            catalog_loaded=catalog_items > 0, catalog_items=catalog_items,
                            degraded=["mock_engine: synthetic demo content, not catalog recommendations", reason])
