from fastapi import APIRouter
from sqlalchemy import inspect, text


from app.db.session import engine

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Airtech ERP API",
    }


@router.get("/health/database")
def database_health_check():
    if engine is None:
        return {
            "status": "not_configured",
            "database": "DATABASE_URL is not configured",
        }

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }
    except Exception:
        return {
            "status": "unhealthy",
            "database": "connection failed",
        }
        
@router.get("/health/database/tables")
def database_tables():
    if engine is None:
        return {
            "status": "not_configured",
            "tables": [],
        }

    try:
        inspector = inspect(engine)
        tables = inspector.get_table_names()

        return {
            "status": "healthy",
            "database": "connected",
            "table_count": len(tables),
            "tables": tables,
        }

    except Exception as exc:
        return {
            "status": "unhealthy",
            "tables": [],
            "error": str(exc),
        }
