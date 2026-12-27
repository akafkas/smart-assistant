from fastapi import WebSocket
from typing import List

from vector_backend.libs.logging.logger import logger

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("updates_ws_connected")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info("updates_ws_disconnected")

    async def broadcast(self, message: str):
        # A copy, because a panel can disconnect while messages are being sent
        for conn in list(self.active_connections):
            try:
                await conn.send_text(message)
            except Exception as e:
                logger.warning("updates_ws_send_failed", error=str(e))

# Global instance
manager = ConnectionManager()
