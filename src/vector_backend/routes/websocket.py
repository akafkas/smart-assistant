from fastapi import WebSocket, WebSocketDisconnect, APIRouter
from ..libs.websockets.manager import manager

router = APIRouter()

@router.websocket("/ws/updates")
async def websocket_updates(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()  # keep connection alive
    except WebSocketDisconnect:
        manager.disconnect(websocket)
