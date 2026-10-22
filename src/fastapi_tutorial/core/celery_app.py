
from celery import Celery
from kombu import Queue

from fastapi_tutorial.core.config import settings

celery_app = Celery(
    "fastapi_tutorial",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/1"
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Manila",
    enable_utc=True,
)

celery_app.conf.task_queues = (
    Queue("celery"),
    Queue("emails"),
)

celery_app.conf.task_default_queue = "celery"

celery_app.conf.imports = (  
    "fastapi_tutorial.tasks.demo",
    "fastapi_tutorial.tasks.email",
)

celery_app.conf.beat_schedule = {
    "scheduled-heartbeat-every-minute": {
        "task": "fastapi_tutorial.tasks.demo.scheduled_heartbeat",
        "schedule": 60.0,
    },
}

# uv run celery -A fastapi_tutorial.core.celery_app:celery_app worker --loglevel=INFO -Q emails
# uv run celery -A fastapi_tutorial.core.celery_app:celery_app worker --loglevel=INFO -Q celery