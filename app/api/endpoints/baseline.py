from fastapi import APIRouter, Request

from app.models.schemas import BaselineRequest, ContentCard

router = APIRouter()


@router.post("/recommendations/baseline", response_model=list[ContentCard])
def baseline(payload: BaselineRequest, request: Request):
    return request.app.state.loaded.engine.get_baseline(payload)
