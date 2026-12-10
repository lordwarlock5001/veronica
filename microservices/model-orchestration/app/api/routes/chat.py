from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_access_service, get_chat_service, get_stream_registry
from app.core.exceptions import ErrorCode, OrchestrationError
from app.core.security import CurrentUser, get_current_user
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse
from app.services.access_service import AccessService
from app.services.chat_service import ChatService, StreamRegistry, new_request_id

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


@router.post(
    "/completions",
    response_model=ChatCompletionResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "JSON, or SSE when stream=true"}},
)
async def chat_completions(
    payload: ChatCompletionRequest,
    response: Response,
    user: CurrentUser = Depends(get_current_user),
    access: AccessService = Depends(get_access_service),
    chat: ChatService = Depends(get_chat_service),
):
    # Authorise before streaming starts, so access errors are real HTTP statuses.
    config = await access.authorize_chat(user, payload.model, stream=payload.stream)
    request_id = new_request_id()
    if payload.stream:
        return StreamingResponse(
            chat.stream(user, config, payload, request_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Request-ID": request_id},
        )
    response.headers["X-Request-ID"] = request_id
    return await chat.complete(user, config, payload, request_id)


@router.post("/completions/{request_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
async def cancel_completion(
    request_id: str,
    user: CurrentUser = Depends(get_current_user),
    streams: StreamRegistry = Depends(get_stream_registry),
):
    if not streams.cancel(request_id, user):
        raise OrchestrationError(ErrorCode.MODEL_NOT_FOUND, "No active stream with this id.")
    return {"request_id": request_id, "status": "cancelling"}
