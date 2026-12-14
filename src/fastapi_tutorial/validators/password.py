from typing import Annotated

from pydantic import AfterValidator

COMMON_PASSWORDS = {
    "password",
    "password123",
    "12345678",
    "123456789",
    "qwerty123",
    "admin123",
}


def validate_password(value: str) -> str:
    if len(value) < 12:
        raise ValueError("Password must contain at least 12 characters")

    if len(value) > 128:
        raise ValueError("Password must not exceed 128 characters")

    if value.lower() in COMMON_PASSWORDS:
        raise ValueError("Password is too common")

    return value


StrongPassword = Annotated[str, AfterValidator(validate_password)]
