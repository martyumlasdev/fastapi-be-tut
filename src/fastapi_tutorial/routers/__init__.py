from fastapi import APIRouter

# from fastapi_tutorial.routers import email_test
from fastapi_tutorial.routers.admin_rbac import router as admin_rbac_router
from fastapi_tutorial.routers.auth import router as auth_router
from fastapi_tutorial.routers.email_test import router as email_test_router
from fastapi_tutorial.routers.notifications import router as notification_router
from fastapi_tutorial.routers.posts_authenticated import (
    router as authenticated_posts_router,
)
from fastapi_tutorial.routers.posts_public import router as public_posts_router
from fastapi_tutorial.routers.tasks import router as tasks_router
from fastapi_tutorial.routers.users import router as users_router
from fastapi_tutorial.routers.websocket import router as websocket_router

api_router = APIRouter()
# Register authenticated static paths before the public /{post_id} route.
api_router.include_router(authenticated_posts_router)
api_router.include_router(public_posts_router)
api_router.include_router(users_router)
api_router.include_router(auth_router)
api_router.include_router(admin_rbac_router)
api_router.include_router(email_test_router)
api_router.include_router(tasks_router)
api_router.include_router(notification_router)
api_router.include_router(websocket_router)
