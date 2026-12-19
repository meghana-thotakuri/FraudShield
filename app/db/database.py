from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import DATABASE_URL

IS_SQLITE = DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if IS_SQLITE else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")   # enforce table links
        cursor.close()


def init_db():
    """Create all tables if they do not exist yet."""
    from app.db import models  # noqa: F401  (loads the table definitions)
    Base.metadata.create_all(bind=engine)


def get_db():
    """Used by the API (Part 8): gives one database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()