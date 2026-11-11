from slowapi import Limiter
from slowapi.util import get_remote_address

from fastapi_tutorial.core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.RATE_LIMIT_REDIS_URL,
    default_limits=["100/minute"],
    headers_enabled=True,
)


# for i in {1..6}; do
#   curl -s -o /dev/null \
#     -w "Attempt $i: HTTP %{http_code}\n" \
#     -X POST http://localhost:8001/auth/login \
#     -d "username=invalid@example.com" \
#     -d "password=wrongpassword"