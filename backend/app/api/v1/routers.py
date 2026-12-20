from fastapi import APIRouter

api_router = APIRouter(prefix="/api/v1")


def include_routers(app) -> None:
    from app.api.v1.auth import router as auth_router

    app.include_router(auth_router)