from datetime import datetime, timedelta, timezone
import hashlib
import logging
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
import jwt
from fastapi_tutorial.core.config import settings
from fastapi_tutorial.core.websocket import ConnectionManager
from fastapi_tutorial.dependencies import CurrentUser, DBSession, oauth2_scheme
from fastapi_tutorial.models import WebSocketTicket

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws")

manager = ConnectionManager()

TEST_USER_ID = 0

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
    await manager.connect(TEST_USER_ID, websocket)

    try:
        while True:
            message = await websocket.receive_text()
            await manager.broadcast(message)

    except WebSocketDisconnect:
        logger.info("Test client disconnected")

    finally:
        manager.disconnect(TEST_USER_ID, websocket)

@router.post("/ticket")
def create_websocket_ticket(
    current_user: CurrentUser,
    db: DBSession,
    token: str = Depends(oauth2_scheme),
):
    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
        options={"require": ["sub", "sid", "exp"]},
    )

    session_id = UUID(payload["sid"])

    raw_ticket = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(
        raw_ticket.encode("utf-8")
    ).hexdigest()

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=60)

    ticket = WebSocketTicket(
        user_id=current_user.id,
        session_id=session_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )

    db.add(ticket)
    db.commit()

    return {
        "ticket": raw_ticket,
        "expires_in": 60,
    }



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
