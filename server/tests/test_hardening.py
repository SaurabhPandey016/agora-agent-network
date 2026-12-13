"""Tests for global error format and endpoint metadata."""

from fastapi.testclient import TestClient
from fastapi.routing import APIRoute

from app.main import app


def test_global_error_format_for_unknown_route() -> None:
    """Unknown routes use the global error envelope."""
    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/not-a-route")
    assert response.status_code == 404
    assert set(response.json()["error"]) == {
        "code",
        "message",
        "request_id",
    }
    assert response.json()["error"]["code"] == "http_error"


def test_global_error_format_for_validation() -> None:
    """Validation errors use the global error envelope."""
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/api/v1/agents/register", json={})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_all_routes_have_metadata() -> None:
    """Every route has a summary, tags, and response model."""
    routes = []
    for route in app.routes:
        original = getattr(route, "original_router", None)
        if original is not None:
            routes.extend(original.routes)
        else:
            routes.append(route)
    for route in routes:
        if not isinstance(route, APIRoute):
            continue
        assert route.summary
        assert route.tags
        assert hasattr(route, "response_model")
