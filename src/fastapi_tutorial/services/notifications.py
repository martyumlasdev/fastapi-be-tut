from fastapi_tutorial.tasks.email import send_email_task


def queue_email_notification(
    recipient: str,
    subject: str,
    body: str,
) -> None:
    send_email_task.delay(
        recipient=recipient,
        subject=subject,
        body=body,
    )
