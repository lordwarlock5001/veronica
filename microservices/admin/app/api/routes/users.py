import logging
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies import get_upstreams
from app.clients.upstream import Upstreams, call
from app.core.exceptions import AdminError
from app.core.security import CurrentUser, require_admin
from app.schemas.admin import GrantRequest, UserCreate, UserUpdate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])


def _not_self(admin: CurrentUser, user_id: str, action: str) -> None:
    if admin.id == user_id:
        raise AdminError("CONFLICT", f"You can't {action} your own account. Ask another admin.", 409)


@router.get("")
async def list_users(
    search: str | None = Query(default=None, max_length=100),
    role: Literal["user", "admin"] | None = None,
    is_active: bool | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    admin: CurrentUser = Depends(require_admin),
    upstreams: Upstreams = Depends(get_upstreams),
):
    return await call(
        upstreams.users, "GET", "/users",
        params={"search": search, "role": role, "is_active": is_active, "skip": skip, "limit": limit},
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)
):
    data = payload.model_dump(exclude={"role"}, exclude_none=True)
    user = await call(upstreams.users, "POST", "/users", json=data)
    if payload.role == "admin":
        user = await call(upstreams.users, "PATCH", f"/users/{user['id']}", json={"role": "admin"})
    return user


@router.get("/{user_id}")
async def get_user(user_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    return await call(upstreams.users, "GET", f"/users/{user_id}")


@router.patch("/{user_id}")
async def update_user(
    user_id: str,
    payload: UserUpdate,
    admin: CurrentUser = Depends(require_admin),
    upstreams: Upstreams = Depends(get_upstreams),
):
    if payload.is_active is False:
        _not_self(admin, user_id, "deactivate")
    if payload.role == "user":
        _not_self(admin, user_id, "remove the admin role from")
    return await call(upstreams.users, "PATCH", f"/users/{user_id}", json=payload.model_dump(exclude_unset=True))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    _not_self(admin, user_id, "delete")
    await call(upstreams.users, "DELETE", f"/users/{user_id}")
    # Their model grants would otherwise be left behind. Best effort: the account is already gone.
    try:
        await call(upstreams.models, "DELETE", f"/api/v1/users/{user_id}/access", token=admin.token)
    except AdminError as err:
        logger.warning("could not clean up grants of deleted user %s: %s", user_id, err.code)
    try:
        await call(upstreams.conversations, "DELETE", f"/api/v1/conversations/by-user/{user_id}", token=admin.token)
    except AdminError as err:
        logger.warning("could not delete conversations of deleted user %s: %s", user_id, err.code)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{user_id}/models")
async def user_models(user_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    return await call(upstreams.models, "GET", f"/api/v1/users/{user_id}/models", token=admin.token)


@router.put("/{user_id}/models/{model_id}")
async def grant_model(
    user_id: str,
    model_id: str,
    payload: GrantRequest,
    admin: CurrentUser = Depends(require_admin),
    upstreams: Upstreams = Depends(get_upstreams),
):
    await call(upstreams.users, "GET", f"/users/{user_id}")  # 404 for a user that does not exist
    return await call(
        upstreams.models, "POST", f"/api/v1/models/{model_id}/access",
        json={"user_id": user_id, **payload.model_dump()}, token=admin.token,
    )


@router.delete("/{user_id}/models/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_model(
    user_id: str, model_id: str, admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)
):
    await call(upstreams.models, "DELETE", f"/api/v1/models/{model_id}/access/{user_id}", token=admin.token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
