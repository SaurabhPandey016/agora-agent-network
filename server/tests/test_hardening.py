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


def test_protected_routes_document_authentication() -> None:
    """Expose required API-key schemes in OpenAPI without changing 401s."""
    schema = app.openapi()
    protected_routes = (
        ("/api/v1/agents/me", "get", "AgentAPIKey", "X-API-Key"),
        (
            "/api/v1/admin/demo/reset",
            "post",
            "AdminToken",
            "X-Admin-Token",
        ),
    )
    for path, method, scheme_name, header_name in protected_routes:
        operation = schema["paths"][path][method]
        assert operation["security"] == [{scheme_name: []}]
        assert (
            schema["components"]["securitySchemes"][scheme_name]["name"]
            == header_name
        )


def test_missing_agent_api_key_uses_global_401_envelope() -> None:
    """Missing credentials retain the domain-authentication response."""
    client = TestClient(app, raise_server_exceptions=False)
    agent_response = client.get("/api/v1/agents/me")
    admin_response = client.post("/api/v1/admin/demo/reset")
    for response in (agent_response, admin_response):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"
        assert response.headers["X-Request-ID"]
