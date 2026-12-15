from fastapi import APIRouter, Depends, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.api.dependencies import get_upstreams
from app.clients.upstream import Upstreams, call_users
from app.core.exceptions import ErrorCode, GatewayError
from app.core.security import CurrentUser, get_current_user
from app.schemas.auth import AdminUserUpdate, UserOut, UserUpdate

router = APIRouter(prefix="/api/v1/users", tags=["users"])


def _own_or_admin(user: CurrentUser, user_id: str) -> None:
    if not user.can_access(user_id):
        # 403 rather than 404: ids are not secret, and the caller is already authenticated.
        raise GatewayError(ErrorCode.ACCESS_DENIED)


@router.get("/{user_id}", response_model=UserOut)
async def get_user(
    user_id: str, user: CurrentUser = Depends(get_current_user), upstreams: Upstreams = Depends(get_upstreams)
):
    _own_or_admin(user, user_id)
    return await call_users(upstreams.users, "GET", f"/users/{user_id}")


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: str,
    payload: dict,
    user: CurrentUser = Depends(get_current_user),
    upstreams: Upstreams = Depends(get_upstreams),
):
    _own_or_admin(user, user_id)
    # Admins may also change is_active and role; for everyone else those fields are rejected
    # (extra="forbid") rather than silently ignored.
    schema = AdminUserUpdate if user.is_admin else UserUpdate
    try:
        data = schema.model_validate(payload)
    except ValidationError as err:
        forbidden = {"is_active", "role"} & set(payload)
        if forbidden and not user.is_admin:
            raise GatewayError(ErrorCode.ACCESS_DENIED, "Only an admin can change these fields.") from None
        raise RequestValidationError(err.errors()) from None
    return await call_users(
        upstreams.users, "PATCH", f"/users/{user_id}", data.model_dump(exclude_unset=True)
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: str, user: CurrentUser = Depends(get_current_user), upstreams: Upstreams = Depends(get_upstreams)
):
    _own_or_admin(user, user_id)
    await call_users(upstreams.users, "DELETE", f"/users/{user_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
