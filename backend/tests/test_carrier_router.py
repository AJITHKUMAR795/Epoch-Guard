"""API tests for /api/carrier Telecom Carrier & Regulator Simulator endpoints."""

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from main import app
from seed import seed_database


@pytest.fixture()
def client():
    """Provide a TestClient backed by an isolated seeded in-memory SQLite database."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    with TestingSession() as db:
        seed_database(db, reset=True)

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_swagger_docs_and_openapi_expose_carrier_routes(client: TestClient) -> None:
    """Verify FastAPI Swagger UI and OpenAPI schema include all /api/carrier endpoints."""
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "Swagger UI" in docs_res.text

    openapi_res = client.get("/openapi.json")
    assert openapi_res.status_code == 200
    paths = openapi_res.json()["paths"]

    expected_paths = {
        "/api/carrier/numbers",
        "/api/carrier/numbers/{e164_number}/disconnect",
        "/api/carrier/numbers/{e164_number}/reactivate",
        "/api/carrier/numbers/{e164_number}/reassign",
        "/api/carrier/clock/advance",
        "/api/carrier/mnrl/effective",
        "/api/carrier/reset-demo",
    }
    assert expected_paths.issubset(set(paths.keys()))


def test_list_disconnect_reactivate_and_effective_mnrl(client: TestClient) -> None:
    """Verify number listing, disconnect into quarantine, same-owner reactivation, and Effective MNRL."""
    res = client.get("/api/carrier/numbers")
    assert res.status_code == 200
    payload = res.json()
    assert payload["total"] == 3
    arjun = next(n for n in payload["numbers"] if n["e164_number"] == "+919876543210")
    assert arjun["status"] == "ACTIVE"
    assert arjun["ownership_epoch"] == 1
    assert arjun["days_in_quarantine"] == 0

    # Disconnect Arjun's number
    disc_res = client.post("/api/carrier/numbers/+919876543210/disconnect")
    assert disc_res.status_code == 200
    assert disc_res.json()["status"] == "DISCONNECTED_QUARANTINE"

    # Effective MNRL now includes +919876543210
    mnrl_res = client.get("/api/carrier/mnrl/effective")
    assert mnrl_res.status_code == 200
    mnrl_data = mnrl_res.json()
    assert any(item["e164_number"] == "+919876543210" for item in mnrl_data["effective_mnrl"])

    # Advance 15 days and check days_in_quarantine
    adv_res = client.post("/api/carrier/clock/advance", json={"days": 15})
    assert adv_res.status_code == 200
    assert adv_res.json()["advanced_days"] == 15

    list_after_15 = client.get("/api/carrier/numbers").json()
    arjun_15 = next(n for n in list_after_15["numbers"] if n["e164_number"] == "+919876543210")
    assert arjun_15["days_in_quarantine"] == 15

    # Reactivate for Arjun Mehta -> preserved epoch 1, cleared from Effective MNRL
    react_res = client.post("/api/carrier/numbers/+919876543210/reactivate")
    assert react_res.status_code == 200
    react_data = react_res.json()
    assert react_data["status"] == "ACTIVE"
    assert react_data["ownership_epoch"] == 1
    assert react_data["days_in_quarantine"] == 0

    mnrl_after_react = client.get("/api/carrier/mnrl/effective").json()
    assert all(item["e164_number"] != "+919876543210" for item in mnrl_after_react["effective_mnrl"])
    assert any(
        item["e164_number"] == "+919876543210" and item["preserved_epoch"] == 1
        for item in mnrl_after_react["cleared_reactivations"]
    )
    assert len(mnrl_after_react["raw_events"]) >= 6


def test_reassign_quarantine_enforcement_bypass_and_reset_demo(client: TestClient) -> None:
    """Verify 90-day quarantine enforcement, force_bypass_90d warning, webhooks, and reset-demo."""
    # Disconnect +919876543210 and advance only 30 days
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 30}).status_code == 200

    # Strict 90-day rule blocks reassignment at 30 days
    blocked = client.post(
        "/api/carrier/numbers/+919876543210/reassign",
        json={"new_subscriber_name": "Priya Nair", "force_bypass_90d": False},
    )
    assert blocked.status_code == 409
    assert "90-day quarantine" in blocked.json()["detail"]

    # Force bypass works with explicit warning flag and triggers webhooks
    bypassed = client.post(
        "/api/carrier/numbers/+919876543210/reassign",
        json={"new_subscriber_name": "Priya Nair", "force_bypass_90d": True},
    )
    assert bypassed.status_code == 200
    bypass_data = bypassed.json()
    assert bypass_data["quarantine_bypassed"] is True
    assert bypass_data["warning"] is not None
    assert bypass_data["number"]["ownership_epoch"] == 2
    assert bypass_data["number"]["current_subscriber_name"] == "Priya Nair"
    assert bypass_data["number"]["status"] == "ACTIVE"
    assert len(bypass_data["triggered_webhooks"]) >= 1
    assert bypass_data["triggered_webhooks"][0]["app_id"] == "quicklife"

    # Reset demo wipes everything back to Day 0
    reset_res = client.post("/api/carrier/reset-demo")
    assert reset_res.status_code == 200
    assert reset_res.json()["status"] == "reset"

    after_reset = client.get("/api/carrier/numbers").json()
    arjun_reset = next(n for n in after_reset["numbers"] if n["e164_number"] == "+919876543210")
    assert arjun_reset["current_subscriber_name"] == "Arjun Mehta"
    assert arjun_reset["ownership_epoch"] == 1
    assert arjun_reset["status"] == "ACTIVE"

    # Full 90-day clean reassignment flow without bypass
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 90}).status_code == 200
    clean_reassign = client.post(
        "/api/carrier/numbers/+919876543210/reassign",
        json={"new_subscriber_name": "Priya Nair", "force_bypass_90d": False},
    )
    assert clean_reassign.status_code == 200
    clean_data = clean_reassign.json()
    assert clean_data["quarantine_bypassed"] is False
    assert clean_data["warning"] is None
    assert clean_data["number"]["ownership_epoch"] == 2
