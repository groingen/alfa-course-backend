from time import perf_counter

from fastapi import APIRouter, Request

from app.core.telemetry import record_recommendations
from app.models.schemas import BrowseResponse, RecommendationsResponse, UserProfile

router = APIRouter()


@router.post("/recommendations", response_model=RecommendationsResponse)
def recommendations(profile: UserProfile, request: Request):
    started = perf_counter()
    loaded = request.app.state.loaded
    if profile.is_skipped:
        browse = BrowseResponse.model_validate(loaded.engine.get_browse())
        tools = [card for card in browse.layer_2_showcase
                 if not card.is_paid and card.item_type in {"document", "calculator", "glossary"}]
        excluded = {card.item_id for card in tools[:2] + browse.layer_3_courses[:1]}
        first = [card for card in browse.layer_2_showcase if card.item_id not in excluded]
        result = RecommendationsResponse(block_1=first[:5], block_2=tools[:2] + browse.layer_3_courses[:1],
                                         telemetry={"cold_start": True})
    else:
        result = RecommendationsResponse.model_validate(loaded.engine.get_recommendations(profile))
    if profile.need != "learn" and result.block_1[0].is_paid:
        raise ValueError("First recommendation must be free for this need")
    return record_recommendations(result, loaded.mode, started)
