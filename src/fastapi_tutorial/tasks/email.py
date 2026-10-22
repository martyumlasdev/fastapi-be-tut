import asyncio

from fastapi_tutorial.core.celery_app import celery_app
from fastapi_tutorial.services.email import send_email


@celery_app.task
def send_email_task(
    recipient: str,
    subject: str,
    body: str,
) -> None:
    asyncio.run(send_email(recipient, subject, body))