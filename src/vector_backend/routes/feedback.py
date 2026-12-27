from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from vector_backend.config import settings
from vector_backend.libs.logging.logger import logger
from vector_backend.storage import get_history_repo
from vector_backend.storage.history_repository import (
    AbstractHistoryRepository,
    AmbiguousTargetError,
    HistoryError,
    StorageUnavailableError,
)
from vector_backend.utils.session_token import read_session_token

router = APIRouter(prefix="/api/feedback")


class MessageFeedbackRequest(BaseModel):
    """Request body for rating an answer: 1 is positive, -1 is negative."""

    message_id: UUID
    feedback_value: Literal[1, -1]


class ToolFeedbackRequest(BaseModel):
    """Request body for rating one tool call of an answer.

    tool_call_id may be left out when the answer used that tool only once.
    """

    message_id: UUID
    tool_name: str = Field(min_length=1)
    feedback_value: Literal[1, -1]
    tool_call_id: UUID | None = None
    target_type: Literal["tool"] = "tool"


async def chat_session(x_session_token: str = Header("")) -> dict:
    """Conversation the caller may rate, taken from the token sent over the WebSocket."""
    session = read_session_token(x_session_token)
    if session is None:
        raise HTTPException(status_code=401, detail="Missing or invalid session token")
    return {"user_id": session[0], "thread_id": session[1]}


def http_error(exc: HistoryError) -> HTTPException:
    """Helper: turn a storage error into an HTTP response without internal details."""
    if isinstance(exc, StorageUnavailableError):
        logger.error("feedback_storage_unavailable", cause=type(exc.__cause__).__name__)
        return HTTPException(status_code=503, detail="Feedback storage is unavailable")
    if isinstance(exc, AmbiguousTargetError):
        return HTTPException(status_code=409, detail="Several tool calls match; send tool_call_id")
    # Not found, and also not the caller's: do not reveal which.
    return HTTPException(status_code=404, detail="Message or tool call not found")


@router.post("/message")
async def message_feedback(
    req: MessageFeedbackRequest,
    session: dict = Depends(chat_session),
    repo: AbstractHistoryRepository = Depends(get_history_repo),
):
    """Rate an answer. A new rating replaces the previous one."""
    try:
        await repo.record_feedback(str(req.message_id), "message", req.feedback_value, **session)
    except HistoryError as exc:
        raise http_error(exc)
    logger.info("feedback_recorded", target_type="message", message_id=str(req.message_id))
    return {"status": "success", "message": "Feedback recorded for message"}


@router.post("/tool")
async def tool_feedback(
    req: ToolFeedbackRequest,
    session: dict = Depends(chat_session),
    repo: AbstractHistoryRepository = Depends(get_history_repo),
):
    """Rate one tool call of an answer, independently of the answer itself."""
    tool_call_id = str(req.tool_call_id) if req.tool_call_id else None
    try:
        await repo.record_feedback(
            str(req.message_id), "tool", req.feedback_value, req.tool_name,
            tool_call_id=tool_call_id, **session)
    except HistoryError as exc:
        raise http_error(exc)
    logger.info("feedback_recorded", target_type="tool", message_id=str(req.message_id),
                tool_call_id=tool_call_id)
    return {"status": "success", "message": "Tool feedback recorded"}


def development_only() -> None:
    """Dependency: answer with a 404 unless ENVIRONMENT is development."""
    if settings.environment != "development":
        raise HTTPException(status_code=404, detail="Not Found")


@router.get("/debug/{message_id}", dependencies=[Depends(development_only)])
async def debug_feedback(
    message_id: UUID,
    session: dict = Depends(chat_session),
    repo: AbstractHistoryRepository = Depends(get_history_repo),
):
    """Stored ratings of one assistant message, without any content or arguments."""
    try:
        return await repo.get_feedback(str(message_id), **session)
    except HistoryError as exc:
        raise http_error(exc)
