import asyncio

from fastapi_tutorial.core.celery_app import celery_app
from fastapi_tutorial.services.email import send_email


@celery_app.task(
    queue="emails",
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3},
    retry_backoff=True,
)
def send_email_task(
    recipient: str,
    subject: str,
    body: str,
) -> None:
    asyncio.run(send_email(recipient, subject, body))
