
import json
import logging
from typing import Any

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


def get_json(redis: Redis, key: str) -> Any | None:
    """Retrieve a JSON value. Return None on cache miss or failure."""
    try:
        value = redis.get(key)

        if value is None:
            return None

        return json.loads(value)

    except (RedisError, json.JSONDecodeError):
        logger.warning(
            "Cache read failed for key %s",
            key,
            exc_info=True,
        )
        return None


def set_json(
    redis: Redis,
    key: str,
    value: Any,
    ttl: int = 60,
) -> bool:
    """Store a JSON-serializable value with an expiration."""
    if ttl <= 0:
        raise ValueError("Cache TTL must be positive")

    serialized = json.dumps(value)

    try:
        return bool(redis.set(key, serialized, ex=ttl))

    except RedisError:
        logger.warning(
            "Cache write failed for key %s",
            key,
            exc_info=True,
        )
        return False


def delete_key(redis: Redis, key: str) -> bool:
    """Delete a cached key."""
    try:
        return bool(redis.delete(key))

    except RedisError:
        logger.warning(
            "Cache deletion failed for key %s",
            key,
            exc_info=True,
        )
        return False


def get_version(redis: Redis, namespace: str) -> int:
    try:
        value = redis.get(f"{namespace}:version")
        return int(value) if value is not None else 1
    except (RedisError, ValueError):
        logger.warning(
            "Cache version lookup failed for %s",
            namespace,
            exc_info=True,
        )
        return 1


def bump_version(redis: Redis, namespace: str) -> int | None:
    try:
        return redis.incr(f"{namespace}:version")
    except RedisError:
        logger.warning(
            "Cache version increment failed for %s",
            namespace,
            exc_info=True,
        )
        return None


# docker exec -it redis redis-cli -n 3

# GET posts:version
# SCAN 0 MATCH posts:list:* COUNT 100