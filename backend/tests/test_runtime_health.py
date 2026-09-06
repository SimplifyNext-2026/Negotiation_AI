from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import app


def test_ready_checks_the_persistent_store():
    response = TestClient(app).get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "reachable"}


def test_cors_origins_are_loaded_from_the_environment(monkeypatch):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "https://demo.example.com, https://review.example.com ",
    )

    settings = Settings.from_env()

    assert settings.cors_allowed_origins == [
        "https://demo.example.com",
        "https://review.example.com",
    ]
