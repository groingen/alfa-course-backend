from fastapi import APIRouter

from app.api.endpoints import baseline, browse, recommendations

api_router = APIRouter(prefix="/api")
api_router.include_router(recommendations.router, tags=["Recommendations"])
api_router.include_router(baseline.router, tags=["Baseline"])
api_router.include_router(browse.router, tags=["Browse"])
