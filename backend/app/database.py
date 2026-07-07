"""Database setup.

SQLite via SQLAlchemy. The database URL can be overridden with the
DATABASE_URL environment variable (tests use an in-memory database).
"""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./talentsphere.db")

engine = create_engine(
    DATABASE_URL,
    # SQLite-specific: allow the connection to be used across FastAPI's threads.
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Session:
    """FastAPI dependency that yields a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
