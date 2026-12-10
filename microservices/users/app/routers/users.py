from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.schemas.user import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    MessageResponse,
    ResetPasswordRequest,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.services.user_service import (
    InvalidResetTokenError,
    UserConflictError,
    UserNotFoundError,
    UserService,
)

router = APIRouter(prefix="/users", tags=["users"])
service = UserService()

NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "User not found")


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(payload: UserCreate):
    try:
        return await service.create_user(payload)
    except UserConflictError as err:
        raise HTTPException(status.HTTP_409_CONFLICT, str(err))


@router.get("/{user_id}", response_model=UserOut)
async def get_user(user_id: str):
    try:
        return await service.get_user(user_id)
    except UserNotFoundError:
        raise NOT_FOUND


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(user_id: str, payload: UserUpdate):
    try:
        return await service.update_user(user_id, payload)
    except UserNotFoundError:
        raise NOT_FOUND
    except UserConflictError as err:
        raise HTTPException(status.HTTP_409_CONFLICT, str(err))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: str):
    try:
        await service.delete_user(user_id)
    except UserNotFoundError:
        raise NOT_FOUND


@router.post(
    "/password/forgot",
    response_model=ForgotPasswordResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def forgot_password(payload: ForgotPasswordRequest):
    token = await service.forgot_password(payload.email)
    # Same message whether or not the email exists, so accounts can't be enumerated.
    response = ForgotPasswordResponse(
        message="If an account with that email exists, a reset link has been sent."
    )
    if token and get_settings().password_reset.return_token_in_response:
        response.reset_token = token
    return response


@router.post("/password/reset", response_model=MessageResponse)
async def reset_password(payload: ResetPasswordRequest):
    try:
        await service.reset_password(payload.token, payload.new_password)
    except InvalidResetTokenError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset token")
    return MessageResponse(message="Password has been reset.")
