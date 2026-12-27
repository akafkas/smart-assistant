from fastapi import WebSocket, WebSocketDisconnect, APIRouter
from ..libs.websockets.manager import manager

router = APIRouter()

@router.websocket("/ws/updates")
async def websocket_updates(websocket: WebSocket):
    """Keep a vector panel connected, so that it receives live updates."""
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()  # keep connection alive
    except WebSocketDisconnect:
        manager.disconnect(websocket)
