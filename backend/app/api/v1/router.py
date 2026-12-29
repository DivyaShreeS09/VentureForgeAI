from fastapi import APIRouter, Depends

from app.api.v1 import (
    analyses,
    assistant,
    auth,
    basemap,
    blueprint,
    design,
    evidence,
    execution,
    health,
    home,
    location,
    models_status,
    network,
    planning,
    predict,
    research,
    startups,
    system_status,
    taxonomy,
    voice,
)
from app.core.config import settings
from app.services import rate_limit

api_router = APIRouter(
    prefix=settings.api_v1_prefix, dependencies=[Depends(rate_limit.guard_storage)]
)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(assistant.router)
api_router.include_router(startups.router)
api_router.include_router(planning.router)
api_router.include_router(blueprint.router)
api_router.include_router(location.router)
api_router.include_router(research.router)
api_router.include_router(design.router)
api_router.include_router(execution.router)
api_router.include_router(evidence.router)
api_router.include_router(home.router)
api_router.include_router(network.router)
api_router.include_router(voice.router)
api_router.include_router(basemap.router)
api_router.include_router(analyses.router)
api_router.include_router(models_status.router)
api_router.include_router(system_status.router)
api_router.include_router(taxonomy.router)
api_router.include_router(predict.router)
