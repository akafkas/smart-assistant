"""Panels that disappear while updates are being sent."""
import pytest
from structlog.testing import capture_logs

from vector_backend.libs.websockets.manager import ConnectionManager


class Panel:
    """Stands in for the WebSocket of a vector panel."""

    client = None

    def __init__(self, on_send=lambda: None):
        """on_send runs before each message is received, for example to raise an error."""
        self.received = []
        self.on_send = on_send

    async def accept(self):
        """Accept the connection."""

    async def send_text(self, message):
        """Receive a message."""
        self.on_send()
        self.received.append(message)


@pytest.mark.asyncio
async def test_others_still_receive_the_update():
    def broken():
        raise RuntimeError("connection lost")
    manager = ConnectionManager()
    leaving = Panel(on_send=lambda: manager.disconnect(leaving))
    first, last = Panel(), Panel()
    for panel in (first, leaving, Panel(on_send=broken), last):
        await manager.connect(panel)

    with capture_logs() as logs:
        await manager.broadcast("update")

    assert first.received == last.received == ["update"]
    assert leaving not in manager.active_connections
    assert [e["event"] for e in logs].count("updates_ws_send_failed") == 1
