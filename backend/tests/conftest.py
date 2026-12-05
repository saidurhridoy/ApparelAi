"""Shared test fixtures.

All API tests must use ONE in-memory database. FastAPI's ``app`` is a module-level
singleton, so a per-module ``dependency_overrides[get_db]`` means the module that
is imported last silently serves every other test module too — which produced
order-dependent failures (a user registered in one module's DB was invisible to
the next).

Import ``client`` / ``TestingSession`` from here instead of building a private
engine in each module.
"""
import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ.setdefault("RATE_LIMIT_REQUESTS", "100000")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402

engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False},
                       poolclass=StaticPool)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)


@pytest.fixture(scope="session")
def api():
    return client


@pytest.fixture()
def db_session():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()
