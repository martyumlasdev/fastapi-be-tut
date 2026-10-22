from fastapi import APIRouter
from pydantic import BaseModel

from fastapi_tutorial.core.celery_app import celery_app
from fastapi_tutorial.tasks.demo import add_numbers, divide_numbers

router = APIRouter(prefix="/tasks", tags=["Tasks"])


class AddNumbersRequest(BaseModel):
    a: int
    b: int


@router.post("/add")
def dispatch_add_numbers(request: AddNumbersRequest):
    result = add_numbers.delay(request.a, request.b)
    
    return {
        "message": "Task queued successfully",
        "task_id": result.id,
    }

@router.get("/{task_id}")
def get_task_status(task_id: str):
    task = celery_app.AsyncResult(task_id)
    
    response = {
        "task_id": task_id,
        "status": task.status,
    }

    if task.successful():
        response["result"] = task.result
    elif task.failed():
        response["error"] = str(task.result)

    return response

@router.post("/divide")
def dispatch_division(request: AddNumbersRequest):
    result = divide_numbers.delay(request.a, request.b)

    return {
        "message": "Task queued successfully",
        "task_id": result.id,
    }