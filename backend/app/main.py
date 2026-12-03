from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings, settings
from app.api.v1.router import api_router

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Airtech ERP Backend API",
)


def cors_options(config: Settings) -> dict:
    """CORSMiddleware options: the listed origins plus an optional regex (e.g. the office LAN)."""
    return {
        "allow_origins": config.CORS_ORIGINS,
        "allow_origin_regex": config.CORS_ORIGIN_REGEX or None,
        "allow_credentials": True,
        "allow_methods": ["*"],
        "allow_headers": ["*"],
    }


app.add_middleware(CORSMiddleware, **cors_options(settings))

app.include_router(
    api_router,
    prefix=settings.API_PREFIX,
)


@app.get("/")
def root():
    return {
        "message": "Airtech ERP Backend is running",
        "version": settings.APP_VERSION,
    }