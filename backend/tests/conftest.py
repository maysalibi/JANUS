from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated test database before importing app
_TEST_DIR = Path(tempfile.mkdtemp(prefix="janus_test_"))
os.environ["JANUS_DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'test.db').as_posix()}"
os.environ["JANUS_STORAGE_ROOT"] = str(_TEST_DIR / "storage")
os.environ["JANUS_EVIDENCE_DIR"] = str(_TEST_DIR / "storage" / "evidence")
os.environ["JANUS_DERIVATIVES_DIR"] = str(_TEST_DIR / "storage" / "derivatives")
os.environ["JANUS_PERSON_IMAGES_DIR"] = str(_TEST_DIR / "storage" / "person_images")
os.environ["JANUS_REPORTS_DIR"] = str(_TEST_DIR / "storage" / "reports")
os.environ["JANUS_TEMP_DIR"] = str(_TEST_DIR / "storage" / "temp")
os.environ["JANUS_INDEXES_DIR"] = str(_TEST_DIR / "storage" / "indexes")
os.environ["JANUS_BACKUPS_DIR"] = str(_TEST_DIR / "storage" / "backups")

from app.database.init_db import init_database  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    db = SessionLocal()
    try:
        init_database(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
