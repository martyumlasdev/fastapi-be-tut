from contextlib import asynccontextmanager
import logging

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi_pagination import add_pagination
from redis import Redis
from slowapi.errors import RateLimitExceeded
from slowapi.extension import _rate_limit_exceeded_handler

import fastapi_tutorial.events
from fastapi_tutorial.core.cache import get_json, set_json
from fastapi_tutorial.core.config import MEDIA_ROOT, settings
from fastapi_tutorial.core.rate_limit import limiter
from fastapi_tutorial.db import Base, engine
from fastapi_tutorial.dependencies import CacheDep
from fastapi_tutorial.middleware.rate_limit import global_rate_limit, redis_client
from fastapi_tutorial.middleware.timing import request_timing
from fastapi_tutorial.routers import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Application starting...")

    cache_redis = Redis.from_url(
        settings.CACHE_REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
    )
    
    app.state.cache_redis = cache_redis
    # Base.metadata.create_all(bind=engine)
    try:

        yield
    finally:
        await redis_client.aclose()
        print("Application shutting down...")


# Base.metadata.create_all(bind=engine)

app = FastAPI(title="FastAPI", lifespan=lifespan)
app.include_router(api_router)
add_pagination(app)

# rate limiting middleware
app.state.limiter = limiter
app.middleware("http")(global_rate_limit)
app.middleware("http")(request_timing)

app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/media",
    StaticFiles(directory=MEDIA_ROOT),
    name="media",
)

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {"message": "Hello World asdfasdf asdf"}


@app.get("/cache-test")
def cache_test(cache: CacheDep):
    set_json(
        cache,
        "test:message",
        {"message": "Redis is working"},
        ttl=60,
    )

    return get_json(cache, "test:message")


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

if __name__ == "__main__":
    uvicorn.run(
        "fastapi_tutorial.main:app",
        host="127.0.0.1",
        port=8001,
        reload=True,
        app_dir="src",
    )
