from fastapi import APIRouter, Depends

from app.api.dependencies import get_upstreams
from app.clients.upstream import Upstreams
from app.core.security import CurrentUser, require_admin
from app.services.providers import fetch_catalog

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("")
async def list_providers(admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    return await fetch_catalog(upstreams, admin)
