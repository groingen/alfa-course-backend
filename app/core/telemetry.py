import json
import logging
from time import perf_counter

from app.models.schemas import RecommendationsResponse

logger = logging.getLogger("alfa.telemetry")


def record_recommendations(result: RecommendationsResponse, mode: str, started: float) -> RecommendationsResponse:
    telemetry = {**result.telemetry, "mode": mode, "latency_ms": round((perf_counter() - started) * 1000, 3)}
    result = result.model_copy(update={"telemetry": telemetry})
    # Log only a bounded scoring allowlist, never profile text or arbitrary model output.
    components = telemetry.get("stage2_top1_components")
    safe_components = None
    if isinstance(components, dict):
        safe_components = {key: value for key, value in components.items()
                           if key in {"cosine", "bayes", "industry", "total"}
                           and type(value) in {int, float}}
        weights = components.get("weights")
        if isinstance(weights, dict):
            safe_components["weights"] = {key: value for key, value in weights.items()
                                           if key in {"sem", "bayes", "industry"}
                                           and type(value) in {int, float}}
    logger.info(json.dumps({"event": "recommendations", "mode": mode,
                            "latency_ms": telemetry["latency_ms"],
                            "stage2_top1_components": safe_components}, allow_nan=False))
    return result
