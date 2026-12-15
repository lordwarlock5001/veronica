from fastapi import APIRouter, Depends, Query, Response, status

from app.core.config import get_settings
from app.core.exceptions import ApiError
from app.core.security import CurrentUser, get_current_user, require_admin
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.conversation import ConversationId, ConversationIn, ConversationList, ConversationOut

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


def get_repository() -> ConversationRepository:
    return ConversationRepository()


@router.get("", response_model=ConversationList)
async def list_conversations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    user: CurrentUser = Depends(get_current_user),
    repo: ConversationRepository = Depends(get_repository),
):
    """The caller's conversations, newest activity first, with their messages."""
    items, total = await repo.list(user.id, skip, limit)
    return ConversationList(items=items, total=total)


@router.get("/{conversation_id}", response_model=ConversationOut)
async def get_conversation(
    conversation_id: ConversationId,
    user: CurrentUser = Depends(get_current_user),
    repo: ConversationRepository = Depends(get_repository),
):
    doc = await repo.get(user.id, conversation_id)
    if doc is None:
        raise ApiError("NOT_FOUND", "Conversation not found.", 404)
    return doc


@router.put("/{conversation_id}", response_model=ConversationOut)
async def save_conversation(
    conversation_id: ConversationId,
    payload: ConversationIn,
    user: CurrentUser = Depends(get_current_user),
    repo: ConversationRepository = Depends(get_repository),
):
    """Create or replace one of the caller's conversations. The id is chosen by the client."""
    limits = get_settings().limits
    if len(payload.messages) > limits.max_messages_per_conversation:
        raise ApiError("INVALID_REQUEST", f"A conversation can hold at most {limits.max_messages_per_conversation} messages.", 422)
    if not await repo.exists(user.id, conversation_id) and await repo.count(user.id) >= limits.max_conversations_per_user:
        raise ApiError("LIMIT_REACHED", f"You can keep at most {limits.max_conversations_per_user} conversations. Delete some first.", 409)
    return await repo.upsert(user.id, conversation_id, {**payload.model_dump(), "id": conversation_id})


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: ConversationId,
    user: CurrentUser = Depends(get_current_user),
    repo: ConversationRepository = Depends(get_repository),
):
    if not await repo.delete(user.id, conversation_id):
        raise ApiError("NOT_FOUND", "Conversation not found.", 404)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_all_conversations(
    user: CurrentUser = Depends(get_current_user), repo: ConversationRepository = Depends(get_repository)
):
    """Delete all of the caller's conversations."""
    await repo.delete_all(user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/by-user/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_conversations(
    user_id: str, _: CurrentUser = Depends(require_admin), repo: ConversationRepository = Depends(get_repository)
):
    """Internal, for the admin service when an account is deleted. Admins can delete a user's
    conversations this way, but there is deliberately no endpoint for reading them."""
    await repo.delete_all(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
