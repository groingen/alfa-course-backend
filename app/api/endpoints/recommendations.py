from time import perf_counter

from fastapi import APIRouter, HTTPException, Request

from app.core.telemetry import record_recommendations
from app.models.schemas import RecommendationsResponse, UserProfile
from app.services.base_engine import ProfileError
from app.services.ranking import build_user_query

router = APIRouter()


def is_browse(profile: UserProfile) -> bool:
    """Section 13 triggers: 'Just browsing' or nothing answered."""
    # An empty user_query (e.g. only "Other or not sure" answered) carries no signal: browse as well.
    return profile.is_skipped or profile.need == "browse" or \
        not build_user_query(profile.need, profile.cluster, profile.industry)


@router.post("/recommendations", response_model=RecommendationsResponse,
             responses={409: {"description": "Browse profile: use GET /api/browse"},
                        422: {"description": "Invalid profile"}})
def recommendations(profile: UserProfile, request: Request):
    started = perf_counter()
    loaded = request.app.state.loaded
    if is_browse(profile):
        # Browse has no blocks, ladder or Stage 2; the layered showcase lives at GET /api/browse.
        raise HTTPException(status_code=409, detail={"mode": "browse", "use": "GET /api/browse"})
    try:
        result = RecommendationsResponse.model_validate(loaded.engine.get_recommendations(profile))
    except ProfileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if profile.need != "learn" and result.block_1[0].is_paid:
        raise ValueError("First recommendation must be free for this need")
    return record_recommendations(result, loaded.mode, started)
