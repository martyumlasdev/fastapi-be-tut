from slowapi import Limiter
from slowapi.util import get_remote_address

from fastapi_tutorial.core.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.RATE_LIMIT_REDIS_URL,
    headers_enabled=True,
)


# for i in {1..6}; do
#   curl -s -o /dev/null \
#     -w "Attempt $i: HTTP %{http_code}\n" \
#     -X POST http://127.0.0.1:8001/auth/login \
#     -d "username=invalid@example.com" \
#     -d "password=wrongpassword"
# done

# for i in {1..105}; do
#     code=$(curl -s -o /dev/null -w "%{http_code}" \
#         http://localhost:8001/posts/)

#     echo "Request $i: $code"
# done
