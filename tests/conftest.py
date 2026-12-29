import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database.session import Base, get_db
from backend.app.main import create_app
from backend.app.services.seed_service import seed_database


@pytest.fixture()
def test_db(tmp_path):
    db_file = tmp_path / "test_daily_digest.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    # Seed minimal categories & one test source
    seed_file = tmp_path / "sources.json"
    seed_payload = {
        "categories": [
            {"id": "business-economy", "name": "Business & Economy", "description": "Business news", "sort_order": 1},
            {"id": "technology-ai", "name": "Technology & AI", "description": "Tech news", "sort_order": 2},
        ],
        "sources": [
            {
                "id": "sample-tech",
                "name": "Sample Tech Feed",
                "category_id": "technology-ai",
                "homepage_url": "https://example.com/",
                "feed_url": "https://example.com/feed.xml",
                "feed_type": "rss",
                "source_type": "editorial",
                "language": "en",
                "country": "US",
                "enabled": False,
                "status": "unverified",
                "notes": "Test fixture",
            }
        ],
    }
    seed_file.write_text(json.dumps(seed_payload), encoding="utf-8")

    db = TestingSession()
    seed_database(db, seed_path=str(seed_file))
    try:
        yield db, TestingSession, engine
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def client(test_db, monkeypatch):
    db, TestingSession, engine = test_db

    # Patch SessionLocal used inside scheduler / routes
    import backend.app.database.session as session_mod
    import backend.app.main as main_mod
    import backend.app.services.scheduler as sched_mod

    monkeypatch.setattr(session_mod, "SessionLocal", TestingSession)
    monkeypatch.setattr(main_mod, "SessionLocal", TestingSession)
    monkeypatch.setattr(sched_mod, "SessionLocal", TestingSession)
    monkeypatch.setattr(main_mod, "init_db", lambda: None)
    monkeypatch.setattr(main_mod, "seed_database", lambda _db: None)
    monkeypatch.setattr(main_mod, "start_scheduler", lambda *a, **kw: None)
    monkeypatch.setattr(main_mod, "stop_scheduler", lambda: None)

    app = create_app()

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, TestingSession
