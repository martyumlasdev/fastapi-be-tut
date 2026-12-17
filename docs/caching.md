# Caching

This application uses Redis to cache selected public post responses. This guide
describes the implementation as it currently exists in the backend.

## What is cached

The public post endpoints use the cache:

| Endpoint | Cached data |
|---|---|
| `GET /posts/` | Paginated post results, keyed by page, page size, and a hash of the search term |
| `GET /posts/{post_id}` | A single post, including its cover-image URL |

The authenticated user's post endpoints are read from the database and are not
cached. The cache is also used by the development-only `GET /cache-test`
endpoint.

## Redis setup and configuration

Redis must be reachable at the URL configured by `CACHE_REDIS_URL`. The
application reads settings from `.env` (see `src/fastapi_tutorial/core/config.py`).
Set `CACHE_TTL_SECONDS` to the desired positive cache lifetime in seconds.
`set_json` rejects zero or negative TTL values.

The application creates a Redis client during FastAPI startup and makes it
available to endpoints through `CacheDep` in
`src/fastapi_tutorial/dependencies.py`. The cache client uses the configured
URL and decodes Redis responses as strings.

## Cache keys and invalidation

Cache values are JSON-serialized. List keys include the current `posts` version,
page, page size, and a short SHA-256 hash of the search string. Detail keys
include the same version and post ID. The version is read from
`posts:version`; when the key is absent, the effective version is `1`.

After a post is created, updated, or deleted, the service increments the
`posts` version. New reads use keys with the new version, so entries from the
previous version are no longer selected and expire by TTL. This is versioned
invalidation rather than deleting every matching list and detail key.

The post cache implementation is in `src/fastapi_tutorial/services/posts.py`;
the JSON and version helpers are in `src/fastapi_tutorial/core/cache.py`.

## Failure behavior and operational notes

- Cache reads, writes, deletes, and version operations log Redis/JSON errors
  and return fallback values instead of failing the request. A failed read
  behaves like a cache miss, so the endpoint can read from the database.
- The version fallback is `1`. If Redis is unavailable during a post mutation,
  the version increment may fail; after Redis recovers, an older version-1
  entry may be served until its TTL expires. This implementation therefore
  favors API availability over strict cache consistency during Redis failures.
- Cache values are temporary; PostgreSQL remains the source of truth.
- The configured TTL controls cached post responses. `GET /cache-test` uses a
  fixed 60-second TTL.
- Redis is also used by rate limiting. Use the intended Redis service and
  database configuration for both features.

## Quick check

With the API and Redis running, request a public posts endpoint more than once.
The first request populates the cache; subsequent requests can use the cached
JSON until the TTL expires or a post mutation changes the version. The
development endpoint `GET /cache-test` returns a small Redis round-trip check.

