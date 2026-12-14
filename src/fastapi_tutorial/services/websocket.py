import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session

from fastapi_tutorial.models import (
    User,
    UserSession,
    WebSocketTicket,
)

TICKET_EXPIRE_SECONDS = 60


def create_websocket_ticket(
    db: Session,
    user: User,
    session_id: UUID,
) -> dict:
    raw_ticket = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()

    ticket = WebSocketTicket(
        user_id=user.id,
        session_id=session_id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(seconds=TICKET_EXPIRE_SECONDS),
    )

    try:
        db.add(ticket)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "ticket": raw_ticket,
        "expires_in": TICKET_EXPIRE_SECONDS,
    }


def consume_websocket_ticket(
    db: Session,
    raw_ticket: str,
) -> int | None:
    token_hash = hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()

    now = datetime.now(UTC)

    valid_session = exists(
        select(1)
        .select_from(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.id == WebSocketTicket.session_id,
            UserSession.user_id == WebSocketTicket.user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
            User.is_active.is_(True),
        )
    )

    statement = (
        update(WebSocketTicket)
        .where(
            WebSocketTicket.token_hash == token_hash,
            WebSocketTicket.used_at.is_(None),
            WebSocketTicket.expires_at > now,
            valid_session,
        )
        .values(used_at=now)
        .returning(WebSocketTicket.user_id)
    )

    try:
        result = db.execute(statement).one_or_none()
        db.commit()
    except Exception:
        db.rollback()
        raise

    return result.user_id if result else None
