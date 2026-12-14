from fastapi_tutorial.core.celery_app import celery_app


@celery_app.task
def add_numbers(a: int, b: int) -> int:
    return a + b


@celery_app.task(
    autoretry_for=(ZeroDivisionError,),
    retry_kwargs={"max_retries": 3},
    retry_backoff=True,
)
def divide_numbers(a: int, b: int) -> float:
    return a / b


@celery_app.task
def scheduled_heartbeat() -> None:
    print("Scheduled task executed!")
