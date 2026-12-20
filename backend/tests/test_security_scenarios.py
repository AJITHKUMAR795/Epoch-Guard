"""Comprehensive end-to-end security verification suite for EpochGuard."""

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from app.models import (
    ActiveSession,
    AppUser,
    EmailAlert,
    GatewayAuditLog,
    PhoneIdentityLink,
    UserAddress,
    UserOrder,
)
from main import app
from routers.gateway import rate_limiter
from seed import seed_database


@pytest.fixture()
def env():
    """Provide an isolated seeded SQLite DB, session factory, and FastAPI TestClient."""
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
        with TestClient(app) as client:
            yield TestingSession, client
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def _gateway_headers() -> dict[str, str]:
    return {"X-EpochGuard-Key": get_settings().epochguard_api_key}


def _disconnect_advance_90d_and_reassign(client: TestClient, new_buyer: str = "Priya Nair") -> None:
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 90}).status_code == 200
    reassign = client.post(
        "/api/carrier/numbers/+919876543210/reassign",
        json={"new_subscriber_name": new_buyer, "force_bypass_90d": False},
    )
    assert reassign.status_code == 200
    assert reassign.json()["number"]["ownership_epoch"] == 2


def test_scenario_1_normal_returning_user_epoch_1(env) -> None:
    """Scenario 1: Arjun logs in on Epoch 1 -> Gateway returns phoneNumberRecycled=False -> access granted."""
    _TestingSession, client = env

    otp_res = client.post(
        "/api/quicklife/auth/request-otp",
        json={"phone_number": "+919876543210", "device_name": "OnePlus 12 (QuickLife Android v4.18)"},
    )
    assert otp_res.status_code == 200
    dev_otp = otp_res.json()["dev_otp"]

    login_res = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": dev_otp,
            "device_name": "OnePlus 12 (QuickLife Android v4.18)",
        },
    )
    assert login_res.status_code == 200
    body = login_res.json()

    assert body["protection_mode"] == "EPOCHGUARD_PROTECTED"
    assert body["account_status"] == "VERIFIED_SAME_OWNER_LOGIN"
    assert body["security_breach_detected"] is False
    assert body["network_trace"]["gateway_response"]["body"]["phoneNumberRecycled"] is False
    assert body["network_trace"]["gateway_response"]["body"]["recommendedAction"] == "ALLOW"
    assert body["user"]["full_name"] == "Arjun Mehta"
    assert len(body["addresses"]) == 2
    assert len(body["orders"]) == 4

    me_res = client.get("/api/quicklife/me", headers={"X-Session-Token": body["session_token"]})
    assert me_res.status_code == 200
    assert me_res.json()["user"]["full_name"] == "Arjun Mehta"


def test_scenario_2_same_owner_reactivation_prevents_false_lockout(env) -> None:
    """Scenario 2: Disconnected 20 days -> reactivated for Arjun -> cleared from Effective MNRL, Epoch 1 kept."""
    _TestingSession, client = env

    # Disconnect Arjun's SIM into quarantine (enters Effective MNRL)
    disc = client.post("/api/carrier/numbers/+919876543210/disconnect")
    assert disc.status_code == 200
    assert disc.json()["status"] == "DISCONNECTED_QUARANTINE"

    mnrl_during_quarantine = client.get("/api/carrier/mnrl/effective").json()
    assert any(item["e164_number"] == "+919876543210" for item in mnrl_during_quarantine["effective_mnrl"])

    # 20 days pass, then Arjun reactivates the SAME SIM
    assert client.post("/api/carrier/clock/advance", json={"days": 20}).status_code == 200
    react = client.post(
        "/api/carrier/numbers/+919876543210/reactivate",
        json={"subscriber_name": "Arjun Mehta"},
    )
    assert react.status_code == 200
    assert react.json()["status"] == "ACTIVE"
    assert react.json()["ownership_epoch"] == 1

    # Effective MNRL removes +919876543210 and records it in cleared_reactivations
    mnrl_after = client.get("/api/carrier/mnrl/effective").json()
    assert all(item["e164_number"] != "+919876543210" for item in mnrl_after["effective_mnrl"])
    assert any(
        item["e164_number"] == "+919876543210" and item["preserved_epoch"] == 1
        for item in mnrl_after["cleared_reactivations"]
    )

    # Arjun logs in smoothly with zero false lockout
    login = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": "123456",
            "device_name": "OnePlus 12 (QuickLife Android v4.18)",
        },
    )
    assert login.status_code == 200
    data = login.json()
    assert data["account_status"] == "VERIFIED_SAME_OWNER_LOGIN"
    assert data["decoupled_previous_owner"] is False
    assert data["network_trace"]["gateway_response"]["body"]["phoneNumberRecycled"] is False
    assert data["network_trace"]["gateway_response"]["body"]["inEffectiveMnrl"] is False
    assert data["network_trace"]["gateway_response"]["body"]["recommendedAction"] == "ALLOW"
    assert len(data["addresses"]) == 2
    assert len(data["orders"]) == 4


def test_scenario_3_naive_mode_breach_reproduction(env) -> None:
    """Scenario 3: 90-day reassignment + NAIVE_OTP -> Priya unlawfully inherits Arjun's addresses and orders."""
    _TestingSession, client = env

    _disconnect_advance_90d_and_reassign(client, "Priya Nair")

    cfg = client.post("/api/quicklife/config", json={"protection_mode": "NAIVE_OTP"})
    assert cfg.status_code == 200
    assert cfg.json()["protection_mode"] == "NAIVE_OTP"

    login = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": "123456",
            "device_name": "Pixel 9 (Priya)",
        },
    )
    assert login.status_code == 200
    body = login.json()

    assert body["security_breach_detected"] is True
    assert body["account_status"] == "INHERITED_PREVIOUS_OWNER_BREACH"
    assert body["user"]["full_name"] == "Arjun Mehta"
    assert len(body["addresses"]) == 2
    assert any("Indiranagar, Bengaluru" in a["full_address"] for a in body["addresses"])
    assert len(body["orders"]) == 4


def test_scenario_4_epochguard_full_protection_and_data_continuity(env) -> None:
    """Scenario 4: 90-day reassignment + EPOCHGUARD_PROTECTED -> decoupling, zero leak, intact original data, backup email."""
    TestingSession, client = env

    with TestingSession() as db:
        arjun = db.query(AppUser).filter(AppUser.backup_email == "arjun.mehta@example.com").one()
        arjun_uuid = arjun.user_uuid
        arjun_initial_session = (
            db.query(ActiveSession)
            .filter(ActiveSession.user_uuid == arjun_uuid)
            .one()
            .session_id
        )

    _disconnect_advance_90d_and_reassign(client, "Priya Nair")

    assert client.get("/api/quicklife/config").json()["protection_mode"] == "EPOCHGUARD_PROTECTED"

    login = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": "123456",
            "device_name": "Pixel 9 (Priya)",
        },
    )
    assert login.status_code == 200
    body = login.json()

    # 1. Gateway flagged phoneNumberRecycled = True
    assert body["network_trace"]["gateway_response"]["body"]["phoneNumberRecycled"] is True
    assert body["network_trace"]["gateway_response"]["body"]["recommendedAction"] == "DECOUPLE_AND_NEW_PROFILE"
    assert body["security_breach_detected"] is False
    assert body["decoupled_previous_owner"] is True
    assert body["new_account_provisioned"] is True

    # 2. Priya receives a brand-new user_uuid with 0 addresses and 0 orders
    assert body["user"]["user_uuid"] != arjun_uuid
    assert body["addresses"] == []
    assert body["orders"] == []
    assert body["linked_phone"]["verified_epoch"] == 2
    assert body["linked_phone"]["is_active"] is True

    # 3. Old phone link deactivated & old sessions revoked
    with TestingSession() as db:
        old_link = (
            db.query(PhoneIdentityLink)
            .filter(PhoneIdentityLink.user_uuid == arjun_uuid)
            .one()
        )
        assert old_link.is_active is False
        assert old_link.unlinked_reason == "SIM_RECYCLED_EPOCH_MISMATCH"

        old_session = (
            db.query(ActiveSession)
            .filter(ActiveSession.session_id == arjun_initial_session)
            .one()
        )
        assert old_session.is_revoked is True

        # 4. Arjun's original user_uuid, addresses, and orders remain intact in DB
        assert db.query(AppUser).filter(AppUser.user_uuid == arjun_uuid).count() == 1
        assert db.query(UserAddress).filter(UserAddress.user_uuid == arjun_uuid).count() == 2
        assert db.query(UserOrder).filter(UserOrder.user_uuid == arjun_uuid).count() == 4

        # 5. Backup email alert created for arjun.mehta@example.com
        alerts = (
            db.query(EmailAlert)
            .filter(EmailAlert.recipient_email == "arjun.mehta@example.com")
            .all()
        )
        assert len(alerts) == 1

    assert (
        client.get("/api/quicklife/me", headers={"X-Session-Token": arjun_initial_session}).status_code
        == 401
    )
    emails_api = client.get("/api/quicklife/emails").json()
    assert emails_api["total"] == 1
    assert emails_api["emails"][0]["recipient_email"] == "arjun.mehta@example.com"


def test_scenario_5_one_tap_not_my_account_emergency_decouple(env) -> None:
    """Scenario 5: Manual 'Not My Account' decoupling cleanly isolates an account breached under Naive Mode."""
    TestingSession, client = env

    with TestingSession() as db:
        arjun_uuid = (
            db.query(AppUser)
            .filter(AppUser.backup_email == "arjun.mehta@example.com")
            .one()
            .user_uuid
        )

    _disconnect_advance_90d_and_reassign(client, "Priya Nair")
    assert (
        client.post("/api/quicklife/config", json={"protection_mode": "NAIVE_OTP"}).status_code
        == 200
    )

    breached_login = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": "123456",
            "device_name": "Pixel 9 (Priya)",
        },
    ).json()
    assert breached_login["security_breach_detected"] is True
    breached_token = breached_login["session_token"]

    # Priya clicks "Not My Account"
    decouple_res = client.post(
        "/api/quicklife/auth/not-my-account",
        headers={"X-Session-Token": breached_token},
        json={"device_name": "Pixel 9 (Priya)"},
    )
    assert decouple_res.status_code == 200
    decoupled = decouple_res.json()

    assert decoupled["security_breach_detected"] is False
    assert decoupled["decoupled_previous_owner"] is True
    assert decoupled["new_account_provisioned"] is True
    assert decoupled["backup_email_alert_sent"] is True
    assert decoupled["user"]["user_uuid"] != arjun_uuid
    assert decoupled["addresses"] == []
    assert decoupled["orders"] == []

    # Breached session token is revoked; new session token has only blank account
    assert client.get("/api/quicklife/me", headers={"X-Session-Token": breached_token}).status_code == 401
    new_me = client.get(
        "/api/quicklife/me", headers={"X-Session-Token": decoupled["session_token"]}
    )
    assert new_me.status_code == 200
    assert new_me.json()["addresses"] == []
    assert new_me.json()["orders"] == []

    # Arjun's link unlinked cleanly & data preserved
    with TestingSession() as db:
        old_link = (
            db.query(PhoneIdentityLink)
            .filter(PhoneIdentityLink.user_uuid == arjun_uuid)
            .one()
        )
        assert old_link.is_active is False
        assert old_link.unlinked_reason == "USER_REPORTED_NOT_MY_ACCOUNT"
        assert db.query(UserOrder).filter(UserOrder.user_uuid == arjun_uuid).count() == 4


def test_scenario_6_zero_pii_privacy_audit_proof(env) -> None:
    """Scenario 6: Inspect every gateway_audit_logs row after blind-mode runs for ZERO raw numbers and ZERO app names."""
    TestingSession, client = env

    # Run Blind Mode check before recycling
    assert (
        client.post(
            "/api/quicklife/auth/verify-otp",
            json={
                "phone_number": "+919876543210",
                "otp": "123456",
                "device_name": "OnePlus 12 (QuickLife Android v4.18)",
            },
        ).status_code
        == 200
    )

    # Reassign and run Blind Mode check after recycling
    _disconnect_advance_90d_and_reassign(client, "Priya Nair")
    assert (
        client.post(
            "/api/quicklife/auth/verify-otp",
            json={
                "phone_number": "+919876543210",
                "otp": "123456",
                "device_name": "Pixel 9 (Priya)",
            },
        ).status_code
        == 200
    )

    # Check both database table rows and API response rows
    with TestingSession() as db:
        db_rows = db.query(GatewayAuditLog).all()
        assert len(db_rows) == 2
        for row in db_rows:
            serialized = (
                f"{row.phone_hash_prefix}|{row.client_tier}|{row.specified_date}|"
                f"{row.recycled_result}|{row.privacy_mode}"
            ).lower()
            assert "9876543210" not in serialized
            assert "+919876543210" not in serialized
            assert "quicklife" not in serialized
            assert "arjun" not in serialized
            assert "priya" not in serialized
            assert len(row.phone_hash_prefix) == 12
            assert all(ch in "0123456789abcdef" for ch in row.phone_hash_prefix)
            assert row.privacy_mode == "BLIND_SALTED_HASH"

    audit_api = client.get("/api/gateway/audit-logs", headers=_gateway_headers())
    assert audit_api.status_code == 200
    logs = audit_api.json()["logs"]
    assert len(logs) == 2
    assert {log["recycled_result"] for log in logs} == {False, True}
    for log in logs:
        raw_blob = str(log).lower()
        assert "9876543210" not in raw_blob
        assert "quicklife" not in raw_blob
