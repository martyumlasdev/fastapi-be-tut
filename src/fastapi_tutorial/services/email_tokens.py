
from itsdangerous import URLSafeTimedSerializer

from fastapi_tutorial.core.config import settings

serializer = URLSafeTimedSerializer(settings.SECRET_KEY)


def create_email_verification_token(user_id: int) -> str:
    return serializer.dumps(
        {"user_id": user_id},
        salt="email-verification",
    )


def verify_email_verification_token(
    token: str,
    max_age: int = 3600,
) -> int:
    data = serializer.loads(
        token,
        salt="email-verification",
        max_age=max_age,
    )
    return int(data["user_id"])
