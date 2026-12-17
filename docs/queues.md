# Background queues

The backend uses Celery with Redis as its message broker and result backend.
FastAPI enqueues work; separate Celery worker processes execute it. Celery Beat
is configured for periodic work.

## Components and current configuration

Celery is configured in `src/fastapi_tutorial/core/celery_app.py`.

| Component | Current configuration |
|---|---|
| Broker | `redis://localhost:6379/0` |
| Result backend | `redis://localhost:6379/1` |
| Queues | `celery` (default) and `emails` |
| Task/result serialization | JSON only |
| Time zone | `Asia/Manila` |

Unlike the cache URL, broker and result-backend URLs are currently hard-coded;
they are not read from application settings or environment variables.

## Tasks and routing

Task definitions are in `src/fastapi_tutorial/tasks/`:

- `demo.py`: `add_numbers`, `divide_numbers`, and a scheduled heartbeat.
- `email.py`: `send_email_task`, routed to the `emails` queue. It retries
  exceptions up to three times with backoff.
- `reports.py`: `generate_post_report`, which counts total and published posts
  and queues its email using the `emails` queue.

`services/notifications.py` also dispatches email notifications using
`send_email_task.delay(...)`. The report recipient in `reports.py` is currently
a placeholder (`marty@example.com`); configure it before using the report task
for real email delivery.

The task registry imports these task modules when the Celery app starts.

## Starting workers and the scheduler

Run commands from the repository root with the project's environment/dependencies
available. The following commands match the current Celery configuration:

```bash
# Default queue
uv run celery -A fastapi_tutorial.core.celery_app:celery_app worker --loglevel=INFO -Q celery

# Email queue
uv run celery -A fastapi_tutorial.core.celery_app:celery_app worker --loglevel=INFO -Q emails

# Periodic task scheduler (run only one Beat scheduler for this schedule)
uv run celery -A fastapi_tutorial.core.celery_app:celery_app beat --loglevel=INFO
```

Redis must be running and reachable at both configured URLs. Start a worker
listening to each queue that should process work. Run Beat separately if
scheduled tasks are needed.

## Periodic tasks

Celery Beat currently schedules:

- `scheduled_heartbeat` every 60 seconds.
- `generate_post_report` daily at midnight in the configured time zone.

Beat publishes scheduled tasks to the broker; a worker still needs to consume
the target queue to execute them.

## Dispatch and status API

The task router exposes these demonstration endpoints:

| Method | Path | Behavior |
|---|---|---|
| `POST` | `/tasks/add` | Enqueues `add_numbers` on the default queue |
| `POST` | `/tasks/divide` | Enqueues `divide_numbers` on the default queue |
| `GET` | `/tasks/{task_id}` | Reads task state and includes its result or error when available |

The POST body for both dispatch routes is JSON with integer fields `a` and `b`.
Successful dispatch returns a Celery `task_id`; use it with the status route.
The status route reads from the configured result backend. A task may remain
pending until a worker consumes it, and result availability depends on the
backend and Celery result settings.

These routes are examples, not a production job-management API. Review
authentication, authorization, input/rate limits, task-result exposure, and
result expiry before exposing them publicly.

## Practical notes

- Queue a task with `.delay(...)` for the default queue or `.apply_async(...,
  queue="emails")` to choose a queue explicitly.
- Pass serializable task arguments (the app is configured to accept JSON).
- Keep long-running or unreliable work in workers rather than blocking a web
  request. A task is asynchronous only when the API dispatches it and a worker
  executes it.
- The current tasks are examples and are not an exactly-once processing
  guarantee. Design side effects to tolerate retries and duplicate delivery.

