import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src import database
from src.app import app
from src.database import Base, get_db
from src.models import TaskModel

logging.getLogger("httpx2").setLevel(logging.WARNING)


@pytest.fixture(scope="session")
def test_engine():
    """Base SQLite temporaire en memoire, partagee entre les threads du client."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def clear_test_data(test_engine):
    """Chaque test commence avec une table tasks vide."""
    with sessionmaker(bind=test_engine)() as db:
        db.query(TaskModel).delete()
        db.commit()


@pytest.fixture
def client(test_engine, monkeypatch):
    """Remplace les sessions et le moteur de demarrage par ceux des tests."""
    test_session_local = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )

    def override_get_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    # init_db() dans lifespan doit aussi utiliser la base de test.
    monkeypatch.setattr(database, "engine", test_engine)
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def pytest_configure(config):
    """Conserve le marker e2e du TP 2."""
    config.addinivalue_line("markers", "e2e: mark test as end-to-end test (slow)")
