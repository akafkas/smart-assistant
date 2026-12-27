from abc import ABC, abstractmethod
from typing import List, Dict


class HistoryError(Exception):
    """Base class for errors that callers of a history repository can handle."""

class InvalidIdentifierError(HistoryError):
    """An ID is not a UUID although the storage backend requires one."""

class OwnershipError(HistoryError):
    """The conversation belongs to a different user."""

class TargetNotFoundError(HistoryError):
    """No matching assistant message or tool call in the caller's conversation."""

class AmbiguousTargetError(HistoryError):
    """A tool name matches several invocations and no tool_call_id was given."""

class ConflictError(HistoryError):
    """An ID is already in use for different data."""

class StorageUnavailableError(HistoryError):
    """The storage backend could not complete the operation."""


def validate_feedback(target_type: str, feedback_value: int, tool_name: str | None) -> None:
    """Check the arguments of record_feedback() before anything is written.

    Raises:
        ValueError: The rating is not 1 or -1, the target type is unknown, or the
            tool name is missing for tool feedback.
    """
    if type(feedback_value) is not int or feedback_value not in (1, -1):
        raise ValueError("feedback_value must be 1 or -1")
    if target_type not in ("message", "tool"):
        raise ValueError("target_type must be 'message' or 'tool'")
    if target_type == "tool" and not tool_name:
        raise ValueError("tool_name is required for tool feedback")


class AbstractHistoryRepository(ABC):
    """What every chat history store can do. The route handlers use only this interface."""

    # True for a store that keeps history permanently. TeeRepository writes to
    # the durable store first.
    durable = False

    @abstractmethod
    async def append(self, user_id: str, thread_id: str,
                     role: str, content: str,
                     metadata: Dict | None = None, *,
                     message_id: str | None = None) -> str:
        """Store a message and return its UUID.

        Repeating a call with the same message_id and data has no effect.
        """

    @abstractmethod
    async def get(self, user_id: str, thread_id: str,
                  limit: int | None = None) -> List[Dict]:
        """Return the newest *limit* messages (all by default), oldest first."""

    @abstractmethod
    async def reset(self, user_id: str, thread_id: str) -> None:
        """Delete a conversation of this user, with its messages, tool calls, and ratings."""

    @abstractmethod
    async def list_threads(self, user_id: str) -> List[str]:
        """Return the IDs of all conversations of a user."""

    @abstractmethod
    async def record_tool_call(self, message_id: str, tool_name: str,
                               args_json: Dict, duration_ms: int | None = None, *,
                               tool_call_id: str | None = None,
                               user_id: str | None = None,
                               thread_id: str | None = None) -> str:
        """Store one tool invocation of an assistant message and return its UUID."""

    @abstractmethod
    async def record_feedback(self, target_id: str, target_type: str,
                              feedback_value: int, tool_name: str | None = None, *,
                              tool_call_id: str | None = None,
                              user_id: str | None = None,
                              thread_id: str | None = None) -> None:
        """Set the rating of an assistant message or of one of its tool calls.

        target_id is always the assistant message ID. For tool feedback,
        tool_call_id selects the invocation; without it, tool_name must match
        exactly one. When user_id and thread_id are given, the message must
        belong to that conversation.
        """

    @abstractmethod
    async def get_feedback(self, message_id: str, *,
                           user_id: str | None = None,
                           thread_id: str | None = None) -> Dict:
        """Return the ratings of an assistant message and its tool calls."""
