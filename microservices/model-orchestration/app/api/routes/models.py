from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_access_service, get_model_service
from app.core.security import CurrentUser, get_current_user, require_admin
from app.schemas.model import (
    AccessibleModel,
    HealthCheckResult,
    ModelConfiguration,
    ModelConfigurationCreate,
    ModelConfigurationUpdate,
)
from app.services.access_service import AccessService
from app.services.model_service import ModelService

router = APIRouter(prefix="/api/v1/models", tags=["models"])


@router.post("", response_model=ModelConfiguration, status_code=status.HTTP_201_CREATED)
async def register_model(
    payload: ModelConfigurationCreate,
    admin: CurrentUser = Depends(require_admin),
    service: ModelService = Depends(get_model_service),
):
    return await service.create(admin, payload)


@router.get(
    "",
    response_model=list[ModelConfiguration] | list[AccessibleModel],
    description="Admins get every configuration; other users get the models granted to them.",
)
async def list_models(
    user: CurrentUser = Depends(get_current_user),
    models: ModelService = Depends(get_model_service),
    access: AccessService = Depends(get_access_service),
):
    if user.is_admin:
        return await models.list_all()
    return await access.list_user_models(user, user.id)


@router.get("/{model_config_id}", response_model=ModelConfiguration | AccessibleModel)
async def get_model(
    model_config_id: str,
    user: CurrentUser = Depends(get_current_user),
    models: ModelService = Depends(get_model_service),
    access: AccessService = Depends(get_access_service),
):
    if user.is_admin:
        return await models.get(model_config_id)
    return await access.get_accessible(user, model_config_id)


@router.put("/{model_config_id}", response_model=ModelConfiguration)
async def update_model(
    model_config_id: str,
    payload: ModelConfigurationUpdate,
    _: CurrentUser = Depends(require_admin),
    service: ModelService = Depends(get_model_service),
):
    return await service.update(model_config_id, payload)


@router.delete("/{model_config_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(
    model_config_id: str,
    _: CurrentUser = Depends(require_admin),
    service: ModelService = Depends(get_model_service),
):
    await service.delete(model_config_id)


@router.post("/{model_config_id}/test", response_model=HealthCheckResult)
async def test_model(
    model_config_id: str,
    _: CurrentUser = Depends(require_admin),
    service: ModelService = Depends(get_model_service),
):
    return await service.test(model_config_id)
