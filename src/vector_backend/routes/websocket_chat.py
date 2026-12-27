import uuid

import structlog
from agents import Runner
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from openai.types.responses import ResponseCompletedEvent, ResponseTextDeltaEvent
from starlette.websockets import WebSocketState

from vector_backend.agent.agent import assistant
from vector_backend.agent.tool_tracking import ToolCallTracker
from vector_backend.libs.logging.logger import logger
from vector_backend.storage import get_history_repo
from vector_backend.storage.history_repository import AbstractHistoryRepository, HistoryError
from vector_backend.utils.session_token import create_session_token

router = APIRouter()

HISTORY_LIMIT = 20


async def ask_agent_with_notifications(question: str, websocket, response_id: str):
    """
    Run the agent. Sends its text as it is written, and tool-start /
    tool-complete events as tools execute.
    Returns the answer, the tool calls that were made, and the number of tokens
    in the final model response (None when the API does not report it).
    """
    async def notify(event: dict):
        """Helper: send an event to the browser, marked with this answer's response_id."""
        await websocket.send_json({**event, "response_id": response_id})

    # Everything the user was shown. The model can also write before it calls a
    # tool, which result.final_output leaves out.
    answer = ""
    starts_paragraph = False

    tracker = ToolCallTracker(notify)
    result = Runner.run_streamed(assistant, question, context=tracker)
    try:
        async for event in result.stream_events():
            data = getattr(event, "data", None)
            if isinstance(data, ResponseCompletedEvent):
                starts_paragraph = bool(answer)
            elif isinstance(data, ResponseTextDeltaEvent) and data.delta:
                text = f"\n\n{data.delta}" if starts_paragraph else data.delta
                starts_paragraph = False
                answer += text
                await notify({"token": text})
    except Exception:
        # Failure of the run as a whole; failed tools are reported individually.
        await notify({"type": "tool_error", "name": "unknown_tool",
                      "error": "Tool execution failed"})
        raise
    finally:
        # Stops the run if the browser left. The SDK has no public method for this.
        result._cleanup_tasks()

    usage = result.raw_responses[-1].usage if result.raw_responses else None
    return answer, tracker.calls, (usage.output_tokens or None) if usage else None


async def save_tool_calls(repo, message_id, tool_calls, user_id, thread_id):
    """Helper: store the tool calls of an answer.

    One that cannot be saved is only logged: the answer itself is already stored.
    """
    for call in tool_calls:
        try:
            await repo.record_tool_call(
                message_id, call["name"], call["args"], call["duration_ms"],
                tool_call_id=call["id"], user_id=user_id, thread_id=thread_id)
        except HistoryError as exc:
            logger.error("tool_call_not_saved", message_id=message_id,
                         tool_call_id=call["id"], error_type=type(exc).__name__)
        else:
            logger.info("tool_call_saved", message_id=message_id,
                        tool_call_id=call["id"], duration_ms=call["duration_ms"])


async def answer_question(websocket, repo, user_id, thread_id, question, response_id):
    """Helper: take one question from being stored to being answered and stored.

    Stores the question, runs the agent on the recent history, stores the answer
    and its tool calls, and then sends the browser the answer's ID.

    Args:
        websocket: Connection that receives the answer and all events.
        repo: Where the history is kept.
        user_id, thread_id: The conversation.
        question: The user's text.
        response_id: Marks all events of this answer.

    Raises:
        HistoryError: The question or the answer could not be stored.
    """
    question_id = await repo.append(user_id, thread_id, "user", question)

    # ── load last 20 messages so the LLM has context ─────────────────
    history = await repo.get(user_id, thread_id, limit=HISTORY_LIMIT)
    # The question was just stored, so it is normally the last entry already.
    if not any(m["id"] == question_id for m in history):
        history.append({"role": "user", "content": question})
    # Simple prompt-prefix technique (works with any LLM API):
    context = "\n".join(f"{m['role']}: {m['content']}" for m in history)

    # 🧠 Ask the agent (with tool usage and RAG)
    answer, tool_calls, token_count = await ask_agent_with_notifications(
        context, websocket, response_id)

    message_id = await repo.append(
        user_id, thread_id, "assistant", answer,
        {"token_count": token_count} if token_count else None)
    logger.info("assistant_message_saved", conversation_id=thread_id, message_id=message_id)
    await save_tool_calls(repo, message_id, tool_calls, user_id, thread_id)

    # The UI enables rating once it knows the stored message's ID.
    await websocket.send_json(
        {"type": "message_id", "message_id": message_id, "response_id": response_id})


@router.websocket("/ws/chat/{user_id}/{thread_id}")
async def chat_websocket(
    websocket: WebSocket,
    user_id: str,
    thread_id: str,
    repo: AbstractHistoryRepository = Depends(get_history_repo),   # inject singleton
):
    """Run one conversation: receive questions and stream the answers.

    First sends the session token that the browser needs for ratings. The
    storage backend comes from the settings, through *repo*.
    """
    await websocket.accept()

    structlog.contextvars.bind_contextvars(
        request_id=str(uuid.uuid4()),
        client_ip=websocket.client.host if websocket.client else "unknown",
    )
    logger.info("ws_opened")

    try:
        # Named feedback_token because the UI treats "token" as answer text.
        await websocket.send_json({
            "type": "session", "feedback_token": create_session_token(user_id, thread_id)})

        while True:
            question = await websocket.receive_text()
            response_id = str(uuid.uuid4())      # links all events of one answer
            try:
                await answer_question(websocket, repo, user_id, thread_id, question, response_id)
            except HistoryError as e:
                logger.error("chat_storage_failed", conversation_id=thread_id,
                             error_type=type(e).__name__)
                await websocket.send_json({
                    "error": "The conversation could not be saved. Please try again.",
                    "response_id": response_id})
            await websocket.send_json({"event": "EOS", "response_id": response_id})

    except WebSocketDisconnect:
        logger.info("ws_closed")

    except Exception as e:
        if websocket.application_state is not WebSocketState.CONNECTED:
            logger.info("ws_closed")         # the browser left before the answer was ready
            return
        logger.error("chat_failed", conversation_id=thread_id, error_type=type(e).__name__,
                     error=str(e)[:300])
        await websocket.send_json({"error": "The assistant could not answer. Please try again."})
        await websocket.close()

    finally:
        structlog.contextvars.clear_contextvars()
