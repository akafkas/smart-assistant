"""Removes sensitive values from tool arguments before they are stored."""
import re
from typing import Any

REDACTED = "[REDACTED]"

_SENSITIVE_KEY = re.compile(
    r"passw(or)?d|passphrase|secret|apikey|authorization|credential|privatekey|cookie|token$"
)
_SENSITIVE_VALUE = re.compile(r"\bsk-[\w-]{16,}|\bBearer\s+[\w.~+/=-]+", re.IGNORECASE)

# Arguments that are private because of what the tool does, not their name.
_SENSITIVE_TOOL_ARGS = {"send_email": {"recipient", "body"}}


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: REDACTED
            if _SENSITIVE_KEY.search(re.sub(r"[^a-z0-9]", "", str(key).lower()))
            else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        return _SENSITIVE_VALUE.sub(REDACTED, value)
    return value


def redact_tool_args(tool_name: str, args: dict) -> dict:
    private = _SENSITIVE_TOOL_ARGS.get(tool_name, set())
    return {
        key: REDACTED if key in private else value
        for key, value in _redact(args).items()
    }
