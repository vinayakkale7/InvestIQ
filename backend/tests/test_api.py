from typing import cast

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.core.config import Settings
from app.main import create_app

HEALTH = "/api/v1/health"
FRONTEND = "http://localhost:3000"


@pytest.fixture
def application(monkeypatch):
    monkeypatch.delenv("INVESTIQ_CORS_ORIGINS", raising=False)
    return create_app(Settings(_env_file=None, database_url=None))


def test_health_and_documentation(application):
    with TestClient(application) as client:
        assert cast(FastAPI, application.app).state.db_sessions is None
        response = client.get(HEALTH)
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

        docs = client.get("/docs")
        assert docs.status_code == 200
        assert "Swagger UI" in docs.text
        operation = client.get("/openapi.json").json()["paths"][HEALTH]["get"]
        assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/HealthResponse",
        }


def test_health_does_not_open_configured_database(monkeypatch):
    def refuse_connection(*args, **kwargs):
        pytest.fail("The database must stay disconnected during startup and liveness checks")

    monkeypatch.setattr(psycopg, "connect", refuse_connection)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://localhost:1/investiq_test",
    )
    app = create_app(settings)
    api = cast(FastAPI, app.app)
    disposed_engines = []
    with TestClient(app) as client:
        sessions = api.state.db_sessions
        with sessions() as session:
            engine = session.get_bind()
            assert engine.dialect.name == "postgresql"
            event.listen(engine, "engine_disposed", disposed_engines.append)
        assert client.get(HEALTH).status_code == 200
    assert disposed_engines == [engine]
    assert api.state.db_sessions is None


@pytest.mark.parametrize("origin", [FRONTEND, "http://127.0.0.1:3000"])
@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def test_cors_allows_frontend_preflights(application, origin, method):
    with TestClient(application) as client:
        response = client.options(HEALTH, headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "content-type",
        })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert method in response.headers["access-control-allow-methods"].split(", ")
    assert "Content-Type" in response.headers["access-control-allow-headers"].split(", ")


def test_cors_denies_unlisted_origin(application):
    with TestClient(application) as client:
        response = client.options(HEALTH, headers={
            "Origin": "https://example.invalid",
            "Access-Control-Request-Method": "POST",
        })
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_routing_errors_keep_status_and_method_header(application):
    with TestClient(application) as client:
        missing = client.get("/health")
        assert missing.status_code == 404
        assert missing.json() == {"error": {"code": "http_404", "message": "Not Found"}}

        wrong_method = client.post(HEALTH)
        assert wrong_method.status_code == 405
        assert wrong_method.headers["allow"] == "GET"
        assert wrong_method.json()["error"]["code"] == "http_405"


def test_validation_and_unexpected_errors(application):
    api = cast(FastAPI, application.app)

    @api.get("/test-validation")
    async def validate(amount: int):
        raise RuntimeError("private error detail")

    with TestClient(application, raise_server_exceptions=False) as client:
        invalid = client.get("/test-validation", params={"amount": "private request value"})
        failed = client.get("/test-validation", params={"amount": 1}, headers={"Origin": FRONTEND})

    assert invalid.status_code == 422
    assert invalid.json() == {"error": {
        "code": "validation_error",
        "message": "Request validation failed.",
        "issues": [{"location": ["query", "amount"], "code": "int_parsing"}],
    }}
    assert failed.status_code == 500
    assert failed.headers["access-control-allow-origin"] == FRONTEND
    assert failed.json() == {"error": {"code": "internal_error", "message": "An unexpected error occurred."}}
