from fastapi import APIRouter, Request

from app.models.schemas import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(request: Request):
    loaded = request.app.state.loaded
    return HealthResponse(engine_mode=loaded.mode, data_loaded=loaded.data_loaded,
                          catalog_loaded=loaded.catalog_loaded, catalog_items=loaded.catalog_items,
                          degraded=loaded.degraded)
