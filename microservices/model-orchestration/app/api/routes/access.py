from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_access_service
from app.core.security import CurrentUser, get_current_user, require_admin
from app.schemas.access import AccessGrant, AccessGrantCreate
from app.schemas.model import AccessibleModel
from app.services.access_service import AccessService

router = APIRouter(prefix="/api/v1", tags=["access"])


@router.post("/models/{model_config_id}/access", response_model=AccessGrant, status_code=status.HTTP_201_CREATED)
async def grant_access(
    model_config_id: str,
    payload: AccessGrantCreate,
    admin: CurrentUser = Depends(require_admin),
    service: AccessService = Depends(get_access_service),
):
    return await service.grant(admin, model_config_id, payload)


@router.get("/models/{model_config_id}/access", response_model=list[AccessGrant])
async def list_grants(
    model_config_id: str,
    _: CurrentUser = Depends(require_admin),
    service: AccessService = Depends(get_access_service),
):
    return await service.list_grants(model_config_id)


@router.get("/users/{user_id}/models", response_model=list[AccessibleModel])
async def list_user_models(
    user_id: str,
    user: CurrentUser = Depends(get_current_user),
    service: AccessService = Depends(get_access_service),
):
    return await service.list_user_models(user, user_id)


@router.delete("/models/{model_config_id}/access/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_access(
    model_config_id: str,
    user_id: str,
    _: CurrentUser = Depends(require_admin),
    service: AccessService = Depends(get_access_service),
):
    await service.revoke(model_config_id, user_id)


@router.delete("/users/{user_id}/access", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_all_access(
    user_id: str,
    _: CurrentUser = Depends(require_admin),
    service: AccessService = Depends(get_access_service),
):
    """Remove every grant of a user (used when the account is deleted)."""
    await service.revoke_all(user_id)
