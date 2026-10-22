
from celery import Celery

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


celery_app.conf.imports = (  
    "fastapi_tutorial.tasks.demo",
    "fastapi_tutorial.tasks.email",
)