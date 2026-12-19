from fastapi import APIRouter
from sqlalchemy import text

from app.config import APP_NAME, APP_VERSION
from app.db.database import engine

router = APIRouter()


@router.get("/health")
def health_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        database = "connected"
    except Exception:
        database = "error"
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION,
            "database": database}