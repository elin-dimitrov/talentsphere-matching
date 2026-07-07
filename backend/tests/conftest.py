"""Test fixtures.

Two substitutions make the tests fast and deterministic:

1. An in-memory SQLite database (fresh per test, no files on disk).
2. A FakeEmbedder that maps text to a small vector by counting topic
   keywords. This gives *predictable* similarity: a "python fastapi"
   profile is provably closer to a "python fastapi" job than a "react"
   profile is — without downloading or running a real model.
"""

import os

# Must be set before the app module (and its engine) is imported.
os.environ["DATABASE_URL"] = "sqlite://"

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import database
from app.database import Base
from app.main import app, get_db, get_embedder

KEYWORDS = ["python", "fastapi", "react", "sql", "kubernetes"]


class FakeEmbedder:
    """Deterministic embedder: one dimension per known keyword."""

    def embed(self, texts):
        vectors = []
        for text in texts:
            lowered = text.lower()
            v = np.array([float(lowered.count(k)) for k in KEYWORDS], dtype=np.float32)
            norm = np.linalg.norm(v)
            vectors.append(v / norm if norm else v)
        return np.stack(vectors)


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # single shared in-memory DB across connections
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    engine.dispose()
