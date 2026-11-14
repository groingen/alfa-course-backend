from time import perf_counter

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from app.core.telemetry import record_recommendations
from app.models.schemas import BrowseResponse, RecommendationsResponse, UserProfile
from app.services.base_engine import ProfileError
from app.services.ranking import build_user_query

router = APIRouter()


def is_browse(profile: UserProfile) -> bool:
    """Section 13 triggers: 'Just browsing' or nothing answered."""
    # An empty user_query (e.g. only "Other or not sure" answered) carries no signal: browse as well.
    return profile.is_skipped or profile.need == "browse" or \
        not build_user_query(profile.need, profile.cluster, profile.industry)


@router.post("/recommendations",
             response_model=Annotated[RecommendationsResponse | BrowseResponse, Field(discriminator="mode")])
def recommendations(profile: UserProfile, request: Request):
    started = perf_counter()
    loaded = request.app.state.loaded
    if is_browse(profile):
        # Browse has no blocks, ladder or Stage 2: the same payload as GET /api/browse, mode="browse".
        result = BrowseResponse.model_validate(loaded.engine.get_browse())
        if profile.excluded_ids:
            excluded = set(profile.excluded_ids)
            for field in ("layer_1_stories", "layer_2_showcase", "layer_3_courses"):
                setattr(result, field, [card for card in getattr(result, field) if card.item_id not in excluded])
        return result
    try:
        result = RecommendationsResponse.model_validate(loaded.engine.get_recommendations(profile))
    except ProfileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if profile.need != "learn" and result.block_1 and result.block_1[0].is_paid:
        raise ValueError("First recommendation must be free for this need")
    return record_recommendations(result, loaded.mode, started)
