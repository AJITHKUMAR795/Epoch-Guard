"""Tests for /api/gateway GSMA CAMARA v0.2.0 Number Recycling Verification Gateway."""

from datetime import datetime, timedelta, timezone
import hashlib

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from main import app
from routers.gateway import rate_limiter
from seed import seed_database


@pytest.fixture()
def client():
    """Provide an isolated TestClient and reset rate limiter between tests."""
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

    rate_limiter.reset()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def _headers(api_key: str | None = None) -> dict[str, str]:
    key = api_key if api_key is not None else get_settings().epochguard_api_key
    return {"X-EpochGuard-Key": key}


def test_api_key_validation_and_rate_limiting(client: TestClient) -> None:
    """Verify X-EpochGuard-Key enforcement and sliding-window rate limiting."""
    # Missing API key -> 401
    res_missing = client.get("/api/gateway/salt/today")
    assert res_missing.status_code == 401

    # Invalid API key -> 401
    res_bad = client.get("/api/gateway/salt/today", headers=_headers("wrong_key"))
    assert res_bad.status_code == 401

    # Valid API key -> 200
    res_ok = client.get("/api/gateway/salt/today", headers=_headers())
    assert res_ok.status_code == 200

    # Temporarily lower rate limit in settings to verify 429 enforcement
    settings = get_settings()
    original_limit = settings.gateway_rate_limit_per_minute
    settings.gateway_rate_limit_per_minute = 3
    rate_limiter.reset()
    try:
        for _ in range(3):
            assert client.get("/api/gateway/salt/today", headers=_headers()).status_code == 200
        limited = client.get("/api/gateway/salt/today", headers=_headers())
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers
    finally:
        settings.gateway_rate_limit_per_minute = original_limit
        rate_limiter.reset()


def test_blind_mode_lifecycle_allow_step_up_reactivate_and_decouple(client: TestClient) -> None:
    """Verify Privacy-Preserving Blind Mode across active, quarantine, reactivate, and reassign states."""
    salt_res = client.get("/api/gateway/salt/today", headers=_headers())
    assert salt_res.status_code == 200
    salt_data = salt_res.json()
    salt_date = salt_data["saltDate"]
    daily_salt = salt_data["salt"]

    phone_hash = hashlib.sha256(f"+919876543210:{daily_salt}".encode("utf-8")).hexdigest()
    linked_date = datetime.fromisoformat(salt_date).replace(tzinfo=timezone.utc)

    # 1. Active original owner -> ALLOW
    check_active = client.post(
        "/api/gateway/v0.2/number-recycling/check",
        headers=_headers(),
        json={
            "phoneHash": phone_hash,
            "saltDate": salt_date,
            "specifiedDate": linked_date.isoformat(),
            "lastVerifiedEpoch": 1,
        },
    )
    assert check_active.status_code == 200
    assert check_active.json()["phoneNumberRecycled"] is False
    assert check_active.json()["inEffectiveMnrl"] is False
    assert check_active.json()["privacyMode"] == "BLIND_SALTED_HASH"
    assert check_active.json()["recommendedAction"] == "ALLOW"

    # 2. Disconnect into quarantine -> STEP_UP_CHALLENGE
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    check_quarantine = client.post(
        "/api/gateway/v0.2/number-recycling/check",
        headers=_headers(),
        json={
            "phoneHash": phone_hash,
            "saltDate": salt_date,
            "specifiedDate": linked_date.isoformat(),
            "lastVerifiedEpoch": 1,
        },
    )
    assert check_quarantine.status_code == 200
    assert check_quarantine.json()["phoneNumberRecycled"] is False
    assert check_quarantine.json()["inEffectiveMnrl"] is True
    assert check_quarantine.json()["recommendedAction"] == "STEP_UP_CHALLENGE"

    # 3. Same-owner reactivation clears Effective MNRL and preserves epoch -> ALLOW
    assert client.post("/api/carrier/numbers/+919876543210/reactivate").status_code == 200
    check_reactivated = client.post(
        "/api/gateway/v0.2/number-recycling/check",
        headers=_headers(),
        json={
            "phoneHash": phone_hash,
            "saltDate": salt_date,
            "specifiedDate": linked_date.isoformat(),
            "lastVerifiedEpoch": 1,
        },
    )
    assert check_reactivated.status_code == 200
    assert check_reactivated.json()["phoneNumberRecycled"] is False
    assert check_reactivated.json()["inEffectiveMnrl"] is False
    assert check_reactivated.json()["recommendedAction"] == "ALLOW"

    # 4. Disconnect, advance 90 days, and reassign -> DECOUPLE_AND_NEW_PROFILE
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 90}).status_code == 200
    assert (
        client.post(
            "/api/carrier/numbers/+919876543210/reassign",
            json={"new_subscriber_name": "Kavya Iyer", "force_bypass_90d": False},
        ).status_code
        == 200
    )

    new_salt_res = client.get("/api/gateway/salt/today", headers=_headers()).json()
    new_phone_hash = hashlib.sha256(
        f"+919876543210:{new_salt_res['salt']}".encode("utf-8")
    ).hexdigest()

    check_reassigned = client.post(
        "/api/gateway/v0.2/number-recycling/check",
        headers=_headers(),
        json={
            "phoneHash": new_phone_hash,
            "saltDate": new_salt_res["saltDate"],
            "specifiedDate": linked_date.isoformat(),
            "lastVerifiedEpoch": 1,
        },
    )
    assert check_reassigned.status_code == 200
    reassigned_body = check_reassigned.json()
    assert reassigned_body["phoneNumberRecycled"] is True
    assert reassigned_body["privacyMode"] == "BLIND_SALTED_HASH"
    assert reassigned_body["recommendedAction"] == "DECOUPLE_AND_NEW_PROFILE"

    # Verify audit logs contain zero raw phone numbers and zero app names
    logs_res = client.get("/api/gateway/audit-logs", headers=_headers())
    assert logs_res.status_code == 200
    logs = logs_res.json()["logs"]
    assert len(logs) == 4
    for entry in logs:
        assert len(entry["phone_hash_prefix"]) == 12
        assert "9876543210" not in entry["phone_hash_prefix"]
        assert entry["client_tier"] == "TIER_1_CONSUMER_APP"
        assert entry["privacy_mode"] == "BLIND_SALTED_HASH"


def test_standard_camara_mode_and_webhook_registration(client: TestClient) -> None:
    """Verify Standard CAMARA Mode (phoneNumber) and hashed webhook registration push."""
    salt_data = client.get("/api/gateway/salt/today", headers=_headers()).json()
    sim_today_dt = datetime.fromisoformat(salt_data["saltDate"]).replace(tzinfo=timezone.utc)

    # Standard CAMARA check before reassignment -> not recycled
    camara_ok = client.post(
        "/api/gateway/v0.2/number-recycling/check",
        headers=_headers(),
        json={
            "phoneNumber": "+919876543210",
            "specifiedDate": sim_today_dt.isoformat(),
        },
    )
    assert camara_ok.status_code == 200
    assert camara_ok.json()["phoneNumberRecycled"] is False
    assert camara_ok.json()["privacyMode"] == "STANDARD_E164"
    assert camara_ok.json()["recommendedAction"] == "ALLOW"

    # Register an additional consumer app webhook subscriber
    reg_res = client.post(
        "/api/gateway/webhooks/register",
        headers=_headers(),
        json={
            "app_id": "urbanride",
            "endpoint": "https://urbanride.example/hooks/epochguard",
            "client_tier": "TIER_1_CONSUMER_APP",
        },
    )
    assert reg_res.status_code == 201
    assert reg_res.json()["app_id"] == "urbanride"

    # Disconnect, fast-forward 90 days, and reassign
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 90}).status_code == 200
    reassign_res = client.post(
        "/api/carrier/numbers/+919876543210/reassign",
        json={"new_subscriber_name": "Meera Krishnan", "force_bypass_90d": False},
    )
    assert reassign_res.status_code == 200
    webhooks = reassign_res.json()["triggered_webhooks"]
    app_ids = {hook["app_id"] for hook in webhooks}
    assert {"quicklife", "urbanride"}.issubset(app_ids)
    # Confirm pushed webhook detail contains blind hash notice and no raw phone number
    for hook in webhooks:
        assert "blind_phone_hash" in hook["detail"]
        assert "e164_number" not in hook["detail"]

    # Standard CAMARA check with old specifiedDate -> recycled = True, DECOUPLE_AND_NEW_PROFILE
    camara_recycled = client.post(
        "/api/gateway/v0.2/number-recycling/check",
        headers=_headers(),
        json={
            "phoneNumber": "+919876543210",
            "specifiedDate": (sim_today_dt + timedelta(days=1)).isoformat(),
        },
    )
    assert camara_recycled.status_code == 200
    body = camara_recycled.json()
    assert body["phoneNumberRecycled"] is True
    assert body["privacyMode"] == "STANDARD_E164"
    assert body["recommendedAction"] == "DECOUPLE_AND_NEW_PROFILE"

    # Audit log for Standard CAMARA mode also stores only 12-char hash prefix
    logs = client.get("/api/gateway/audit-logs", headers=_headers()).json()["logs"]
    assert logs[0]["privacy_mode"] == "STANDARD_E164"
    assert logs[0]["recycled_result"] is True
    assert "9876543210" not in logs[0]["phone_hash_prefix"]
