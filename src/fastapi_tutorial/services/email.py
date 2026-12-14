from fastapi_mail import MessageSchema, MessageType

from fastapi_tutorial.core.mail import mail


async def send_email(
    recipient: str,
    subject: str,
    body: str,
) -> None:
    message = MessageSchema(
        subject=subject,
        recipients=[recipient],
        body=body,
        subtype=MessageType.html,
    )

    await mail.send_message(message)
