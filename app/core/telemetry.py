import json
import logging
from time import perf_counter

from app.models.schemas import RecommendationsResponse

logger = logging.getLogger("alfa.telemetry")
# Decision flags only; the answers themselves (need, cluster, industry) are never logged.
FLAGS = ("user_level", "level_source", "unknown_quota_applied", "quota_forced", "quota_reduced",
         "block_2_quota_forced", "block_2_quota_reduced", "no_free_first", "paid_first_swapped",
         "paid_slot", "candidate_source", "calibration_decision_id")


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
    flags = {key: telemetry[key] for key in FLAGS if type(telemetry.get(key)) in {bool, str}}
    logger.info(json.dumps({"event": "recommendations", "mode": mode,
                            "latency_ms": telemetry["latency_ms"], **flags,
                            "stage2_top1_components": safe_components}, allow_nan=False))
    return result
