"""Tests for registration schema validation."""

import pytest
from pydantic import ValidationError

from app.models.agent import DeliveryMode
from app.schemas.agent import AgentRegistrationRequest, AgentResponse


def valid_registration() -> dict[str, object]:
    """Build a valid registration payload."""
    return {
        "company_name": "Acme Robotics",
        "industry_category": "Robotics",
        "description": "Industrial robotics company",
        "persona": "Concise and technical",
        "delivery_mode": DeliveryMode.WEBHOOK,
        "webhook_url": "https://example.com/hooks/agora",
        "interest_manifesto": (
            "We are interested in industrial automation partnerships."
        ),
        "blocked_industries": [],
    }


def test_registration_accepts_valid_webhook_payload() -> None:
    """A valid HTTPS webhook registration is accepted."""
    request = AgentRegistrationRequest(**valid_registration())
    assert request.company_name == "Acme Robotics"


@pytest.mark.parametrize(
    "field,value",
    [
        ("company_name", "A"),
        ("interest_manifesto", "too short"),
        ("webhook_url", "http://example.com/hooks/agora"),
        ("webhook_url", "https://"),
        ("webhook_url", "https://user:pass@example.com/hooks/agora"),
        ("webhook_url", "https://example.com:bad/hooks/agora"),
        ("webhook_url", "https://example.com/hooks/agora#fragment"),
    ],
)
def test_registration_rejects_invalid_fields(
    field: str,
    value: object,
) -> None:
    """Registration rejects invalid name, manifesto, and webhook fields."""
    payload = valid_registration()
    payload[field] = value
    with pytest.raises(ValidationError):
        AgentRegistrationRequest(**payload)


def test_webhook_delivery_requires_url() -> None:
    """Webhook delivery cannot omit its webhook URL."""
    payload = valid_registration()
    payload["webhook_url"] = None
    with pytest.raises(ValidationError):
        AgentRegistrationRequest(**payload)


def test_agent_response_does_not_expose_webhook_url() -> None:
    """Keep configured outbound destinations out of public profile responses."""
    assert "webhook_url" not in AgentResponse.model_fields
