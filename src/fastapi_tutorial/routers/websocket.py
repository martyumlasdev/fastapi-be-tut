import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from fastapi_tutorial.core.websocket import manager
from fastapi_tutorial.dependencies import AuthenticatedSession, DBSession
from fastapi_tutorial.services.websocket import (
    consume_websocket_ticket,
    create_websocket_ticket,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws")

TEST_USER_ID = 0


@router.post("/ticket")
def issue_websocket_ticket(
    auth: AuthenticatedSession,
    db: DBSession,
):
    user, user_session = auth

    return create_websocket_ticket(
        db=db,
        user=user,
        session_id=user_session.id,
    )


@router.websocket("/echo")
async def websocket_echo(websocket: WebSocket):
    await websocket.accept()
    logger.info("WebSocket client connected")

    try:
        while True:
            message = await websocket.receive_text()

            await websocket.send_json(
                {
                    "type": "echo",
                    "message": message,
                }
            )

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")


@router.websocket("/broadcast")
async def websocket_broadcast(websocket: WebSocket):
    await manager.connect(TEST_USER_ID, websocket)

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
        manager.disconnect(TEST_USER_ID, websocket)

        logger.info(
            "Active connections: %s",
            len(manager.active_connections),
        )


@router.websocket("/notifications")
async def websocket_notifications(
    websocket: WebSocket,
    ticket: str,
    db: DBSession,
):
    try:
        user_id = consume_websocket_ticket(
            db=db,
            raw_ticket=ticket,
        )
    finally:
        db.close()

    if user_id is None:
        await websocket.close(
            code=1008,
            reason="Invalid or expired ticket",
        )
        return

    await manager.connect(user_id, websocket)

    logger.info("Authenticated WebSocket connected: user_id=%s", user_id)

    try:
        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: user_id=%s", user_id)

    finally:
        manager.disconnect(user_id, websocket)


# Frontend
#    |
#    | POST /ws/ticket (Bearer access token)
#    v
# FastAPI
#    |
#    | Validate CurrentUser + session
#    | Generate random ticket
#    | Store SHA-256 hash
#    v
# PostgreSQL
#    |
#    | Return raw ticket
#    v
# Frontend
#    |
#    | WebSocket connection with ticket
#    v
# FastAPI
#    |
#    | Validate and consume ticket
#    | Register authenticated user
#    v
# ConnectionManager
