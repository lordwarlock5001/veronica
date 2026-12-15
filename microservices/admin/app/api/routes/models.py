from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import get_upstreams
from app.clients.upstream import Upstreams, call
from app.core.exceptions import AdminError
from app.core.security import CurrentUser, require_admin
from app.schemas.admin import GrantRequest, ModelCreate, ModelUpdate
from app.services.providers import fetch_catalog

router = APIRouter(prefix="/models", tags=["models"])


async def _check_credential(upstreams: Upstreams, admin: CurrentUser, payload: ModelUpdate) -> None:
    """Keys live in the server's environment. A model may only name one of the variables the
    model-orchestration service allows, and Bedrock takes no per-model credential at all."""
    catalog = await fetch_catalog(upstreams, admin)
    provider = next((p for p in catalog["providers"] if p["id"] == payload.provider), None)
    if provider is None:
        known = ", ".join(p["id"] for p in catalog["providers"])
        raise AdminError("INVALID_CONFIGURATION", f"Unknown provider '{payload.provider}'. Available: {known}.", 422)
    ref = payload.credential_ref
    if ref is None:
        return
    if provider["credential"]["mode"] != "optional_env":
        raise AdminError(
            "INVALID_CONFIGURATION", f"{provider['label']} does not take a credential. It uses the server's own AWS credentials.", 422
        )
    allowed = {v["name"] for v in provider["credential"]["env_vars"]}
    if ref.name not in allowed:
        raise AdminError(
            "INVALID_CONFIGURATION",
            f"{ref.name} is not an allowed environment variable. Choose one of: {', '.join(sorted(allowed)) or 'none configured'}.",
            422,
        )


def _body(payload: ModelUpdate, **extra) -> dict:
    return {**payload.model_dump(exclude_none=True, exclude_unset=False), **extra}


@router.get("")
async def list_models(admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    return await call(upstreams.models, "GET", "/api/v1/models", token=admin.token)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_model(
    payload: ModelCreate, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)
):
    await _check_credential(upstreams, admin, payload)
    return await call(upstreams.models, "POST", "/api/v1/models", json=_body(payload), token=admin.token)


@router.get("/{model_id}")
async def get_model(model_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    return await call(upstreams.models, "GET", f"/api/v1/models/{model_id}", token=admin.token)


@router.put("/{model_id}")
async def update_model(
    model_id: str,
    payload: ModelUpdate,
    admin: CurrentUser = Depends(require_admin),
    upstreams: Upstreams = Depends(get_upstreams),
):
    await _check_credential(upstreams, admin, payload)
    return await call(upstreams.models, "PUT", f"/api/v1/models/{model_id}", json=_body(payload), token=admin.token)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(model_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    await call(upstreams.models, "DELETE", f"/api/v1/models/{model_id}", token=admin.token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{model_id}/test")
async def test_model(model_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    return await call(upstreams.models, "POST", f"/api/v1/models/{model_id}/test", token=admin.token)


@router.get("/{model_id}/access")
async def list_access(model_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    return await call(upstreams.models, "GET", f"/api/v1/models/{model_id}/access", token=admin.token)
