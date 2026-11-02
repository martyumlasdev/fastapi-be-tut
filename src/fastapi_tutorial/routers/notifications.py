
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from fastapi_tutorial.dependencies import CurrentUser, DBSession
from fastapi_tutorial.models import Notification
from fastapi_tutorial.schema import (
    NotificationReadResponse,
    NotificationResponse,
)

router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)


@router.get("/", response_model=list[NotificationResponse])
def list_notifications(
    db: DBSession,
    current_user: CurrentUser,
):
    notifications = db.scalars(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
    ).all()

    return notifications


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationReadResponse,
)
def mark_notification_as_read(
    notification_id: int,
    db: DBSession,
    current_user: CurrentUser,
):
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
        )
    )

    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )

    notification.is_read = True
    db.commit()

    return {"message": "Notification marked as read"}
