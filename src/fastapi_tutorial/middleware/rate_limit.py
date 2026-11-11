import time

from fastapi import Request
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from fastapi_tutorial.core.config import settings

redis_client = Redis.from_url(
    settings.RATE_LIMIT_REDIS_URL,
    decode_responses=True,
)


async def global_rate_limit(request: Request, call_next):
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

    count = await redis_client.incr(key)

    if count == 1:
        await redis_client.expire(key, 60)

    if count > 100:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests"},
        )

    return await call_next(request)