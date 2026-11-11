from fastapi import APIRouter, Request

from app.models.schemas import BrowseResponse

router = APIRouter()


@router.get("/browse", response_model=BrowseResponse)
def browse(request: Request):
    return request.app.state.loaded.engine.get_browse()
