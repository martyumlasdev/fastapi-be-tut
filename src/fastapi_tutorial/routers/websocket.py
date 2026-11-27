import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from fastapi_tutorial.core.websocket import ConnectionManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws")

manager = ConnectionManager()

@router.websocket("/echo")
async def websocket_echo(websocket: WebSocket):
    await websocket.accept()

    logger.info("WebSocket client connected")

    try:
        while True:
            message = await websocket.receive_text()

            await websocket.send_json({
                "type": "echo",
                "message": message,
            })

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")


@router.websocket("/broadcast")
async def websocket_broadcast(websocket: WebSocket):
    await manager.connect(websocket)

    logger.info(
        "Active connections: %s",
        len(manager.active_connections),
    )

    try:
        while True:
            message = await websocket.receive_text()
            await manager.broadcast(message)

    except WebSocketDisconnect:
        logger.info("Client disconnected")

    finally:
        manager.disconnect(websocket)

        logger.info(
            "Active connections: %s",
            len(manager.active_connections),
        )