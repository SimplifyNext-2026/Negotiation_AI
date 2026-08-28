from fastapi.testclient import TestClient

from backend.app.domain.policy import HardConstraints, UserPolicy
from backend.app.main import app


client = TestClient(app)


def test_existing_frontend_api_routes_remain_registered() -> None:
    assert client.post(
        "/api/chat", json={"session_id": "test", "message": "hello"}
    ).status_code == 200
    assert any(
        getattr(route, "path", None) == "/api/events/stream"
        and "GET" in (getattr(route, "methods", None) or set())
        for route in app.routes
    )


def test_mock_search_endpoint_runs_deterministic_pipeline() -> None:
    response = client.post(
        "/api/listings/search",
        json={
            "policy": {
                "hard_constraints": {
                    "max_rent": 3500,
                    "min_bedrooms": 2,
                    "furnished": True,
                },
                "soft_preferences": {
                    "max_mrt_minutes": 10,
                    "target_rent": 3200,
                },
                "negotiation_authority": {},
            },
            "limit": 3,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_found"] == 25
    assert body["qualified_count"] == 8
    assert body["shortlisted_count"] == 3
    assert body["listings"][0]["listing"]["listing_id"] == "SG-002"


def test_parse_endpoint_uses_requirement_agent(monkeypatch: object) -> None:
    class FakeAgent:
        def parse(self, text: str) -> UserPolicy:
            assert text == "2BR under $3500"
            return UserPolicy(
                hard_constraints=HardConstraints(max_rent=3500, min_bedrooms=2)
            )

    monkeypatch.setattr(  # type: ignore[attr-defined]
        "backend.app.api.requirements.get_requirement_agent", lambda: FakeAgent()
    )
    response = client.post(
        "/api/requirements/parse", json={"message": "2BR under $3500"}
    )

    assert response.status_code == 200
    policy = response.json()["policy"]
    assert policy["hard_constraints"]["max_rent"] == 3500
    assert policy["negotiation_authority"]["binding_acceptance"] is False
