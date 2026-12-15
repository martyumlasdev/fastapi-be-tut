
import logging

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from fastapi_tutorial.core.websocket import manager
from fastapi_tutorial.dependencies import AuthenticatedSession, DBSession
from fastapi_tutorial.services.websocket import (
    consume_websocket_ticket,
    create_websocket_ticket,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws")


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


@router.websocket("/connect")
async def websocket_connect(
    websocket: WebSocket,
    db: DBSession,
    ticket: str = Query(...),
):
    user_id = consume_websocket_ticket(db, ticket)

    if user_id is None:
        await websocket.close(
            code=1008,
            reason="Invalid or expired ticket",
        )
        return

    await manager.connect(user_id, websocket)

    try:
        while True:
            message = await websocket.receive_text()

            await websocket.send_json(
                {
                    "type": "message",
                    "message": message,
                }
            )
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: user_id=%s", user_id)
    finally:
        manager.disconnect(user_id, websocket)
