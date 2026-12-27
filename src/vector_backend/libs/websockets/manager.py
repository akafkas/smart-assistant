from fastapi import WebSocket
from typing import List

from vector_backend.libs.logging.logger import logger

class ConnectionManager:
    """Keeps track of the open vector panels and sends them live updates."""

    def __init__(self):
        """Start without any connections."""
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        """Accept a panel's WebSocket and include it in broadcasts."""
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("updates_ws_connected")

    def disconnect(self, websocket: WebSocket):
        """Stop sending updates to a panel that has left."""
        self.active_connections.remove(websocket)
        logger.info("updates_ws_disconnected")

    async def broadcast(self, message: str):
        """Send a text message to every open panel. A failed send is logged and skipped."""
        # A copy, because a panel can disconnect while messages are being sent
        for conn in list(self.active_connections):
            try:
                await conn.send_text(message)
            except Exception as e:
                logger.warning("updates_ws_send_failed", error=str(e))

# Global instance
manager = ConnectionManager()
