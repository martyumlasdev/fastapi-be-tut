from fastapi import APIRouter, HTTPException
from pydantic import EmailStr

from fastapi_tutorial.services.email import send_email

router = APIRouter(prefix="/email-test", tags=["Email Test"])


@router.post("/send")
async def test_email(recipient: EmailStr):
    try:
        await send_email(
            recipient=str(recipient),
            subject="FastAPI Email Test",
            body="<h1>Email is working!</h1><p>Your FastAPI email service is configured.</p>",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Failed to send test email.",
        ) from exc

    return {"message": "Email sent successfully"}
