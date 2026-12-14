import time

from fastapi import Request


async def request_timing(request: Request, call_next):
    start = time.perf_counter()

    response = await call_next(request)

    duration = time.perf_counter() - start

    response.headers["X-Process-Time"] = f"{duration:.4f}"

    return response
