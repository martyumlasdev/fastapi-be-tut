import logging
import time

from fastapi import Request
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError

from fastapi_tutorial.core.config import settings

logger = logging.getLogger(__name__)

redis_client = Redis.from_url(
    settings.RATE_LIMIT_REDIS_URL,
    decode_responses=True,
)

LIMIT = 100
WINDOW_SECONDS = 60

# Atomic increment + expiration.
INCREMENT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])

if count == 1 thend
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end

return count
"""

increment_counter = redis_client.register_script(INCREMENT_SCRIPT)


async def global_rate_limit(request: Request, call_next):

    # Do not count CORS preflight requests.
    if request.method == "OPTIONS":
        return await call_next(request)
    
    if request.url.path in {
        "/docs",
        "/redoc",
        "/openapi.json",
        "/health",
    }:
        return await call_next(request)

    client_ip = request.client.host if request.client else "unknown"

    window = int(time.time() // 60)
    key = f"global_rate_limit:{client_ip}:{window}"

    try:
        count = await increment_counter(
            keys=[key],
            args=[WINDOW_SECONDS + 1],
        )
    except RedisError:
        # Fail open: Redis outage should not take down the API.
        logger.exception("Global rate limiter Redis failure")
        return await call_next(request)
    if count > LIMIT:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests"},
        )

    return await call_next(request)