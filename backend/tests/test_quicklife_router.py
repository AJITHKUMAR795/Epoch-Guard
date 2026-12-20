"""Tests for /api/quicklife consumer app flows: NAIVE_OTP breach vs EPOCHGUARD_PROTECTED."""

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import ActiveSession, AppUser, PhoneIdentityLink, UserAddress, UserOrder
from main import app
from routers.gateway import rate_limiter
from seed import seed_database


@pytest.fixture()
def db_and_client():
    """Provide an isolated TestClient and session factory backed by seeded in-memory SQLite."""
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
            yield TestingSession, test_client
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def test_naive_otp_breach_and_not_my_account_decouple(db_and_client) -> None:
    """In NAIVE_OTP mode, SIM reassignment leaks previous owner's data until one-tap decouple."""
    _TestingSession, client = db_and_client

    # Reassign Arjun's number after 90-day quarantine to Priya Nair
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 90}).status_code == 200
    assert (
        client.post(
            "/api/carrier/numbers/+919876543210/reassign",
            json={"new_subscriber_name": "Priya Nair", "force_bypass_90d": False},
        ).status_code
        == 200
    )

    # Toggle QuickLife to vulnerable NAIVE_OTP mode
    cfg_res = client.post(
        "/api/quicklife/config",
        json={"protection_mode": "NAIVE_OTP", "privacy_mode": "BLIND_SALTED_HASH"},
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["protection_mode"] == "NAIVE_OTP"

    # Request OTP returns simulated SMS dev_otp
    otp_req = client.post(
        "/api/quicklife/auth/request-otp",
        json={"phone_number": "+919876543210", "device_name": "iPhone 16 (Priya)"},
    )
    assert otp_req.status_code == 200
    dev_otp = otp_req.json()["dev_otp"]
    assert dev_otp == "123456"

    # Verify OTP in NAIVE_OTP -> BREACH! Exposes Arjun Mehta's profile, addresses, and orders
    verify_res = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": dev_otp,
            "device_name": "iPhone 16 (Priya)",
        },
    )
    assert verify_res.status_code == 200
    body = verify_res.json()
    assert body["security_breach_detected"] is True
    assert body["account_status"] == "INHERITED_PREVIOUS_OWNER_BREACH"
    assert body["user"]["full_name"] == "Arjun Mehta"
    assert len(body["addresses"]) == 2
    assert len(body["orders"]) == 4
    assert body["network_trace"] is None

    breached_token = body["session_token"]
    me_res = client.get("/api/quicklife/me", headers={"X-Session-Token": breached_token})
    assert me_res.status_code == 200
    assert me_res.json()["user"]["full_name"] == "Arjun Mehta"

    # One-tap "Not My Account" decouples Arjun and provisions a blank profile for Priya
    decouple_res = client.post(
        "/api/quicklife/auth/not-my-account",
        headers={"Authorization": f"Bearer {breached_token}"},
        json={"device_name": "iPhone 16 (Priya)"},
    )
    assert decouple_res.status_code == 200
    decouple_data = decouple_res.json()
    assert decouple_data["decoupled_previous_owner"] is True
    assert decouple_data["new_account_provisioned"] is True
    assert decouple_data["backup_email_alert_sent"] is True
    assert decouple_data["addresses"] == []
    assert decouple_data["orders"] == []

    # Previous breached token is now revoked
    assert client.get("/api/quicklife/me", headers={"X-Session-Token": breached_token}).status_code == 401


def test_epochguard_protected_decouples_notifies_and_preserves_original_data(db_and_client) -> None:
    """In EPOCHGUARD_PROTECTED mode, recycled SIM login auto-decouples with zero data leak."""
    TestingSession, client = db_and_client

    with TestingSession() as db:
        arjun = db.query(AppUser).filter(AppUser.backup_email == "arjun.mehta@example.com").one()
        arjun_uuid = arjun.user_uuid
        arjun_old_session = (
            db.query(ActiveSession)
            .filter(ActiveSession.user_uuid == arjun_uuid)
            .one()
            .session_id
        )

    # Disconnect + advance 90 days + reassign
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 90}).status_code == 200
    assert (
        client.post(
            "/api/carrier/numbers/+919876543210/reassign",
            json={"new_subscriber_name": "Priya Nair", "force_bypass_90d": False},
        ).status_code
        == 200
    )

    # Ensure EPOCHGUARD_PROTECTED + BLIND_SALTED_HASH
    cfg_res = client.get("/api/quicklife/config")
    assert cfg_res.status_code == 200
    assert cfg_res.json()["protection_mode"] == "EPOCHGUARD_PROTECTED"
    assert cfg_res.json()["privacy_mode"] == "BLIND_SALTED_HASH"

    # New SIM owner logs in with OTP
    verify_res = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": "123456",
            "device_name": "Samsung Galaxy S25 (Priya)",
        },
    )
    assert verify_res.status_code == 200
    body = verify_res.json()

    assert body["security_breach_detected"] is False
    assert body["decoupled_previous_owner"] is True
    assert body["new_account_provisioned"] is True
    assert body["backup_email_alert_sent"] is True
    assert body["account_status"] == "DECOUPLED_AND_NEW_PROFILE_PROVISIONED"
    assert body["user"]["user_uuid"] != arjun_uuid
    assert body["addresses"] == []
    assert body["orders"] == []
    assert body["linked_phone"]["verified_epoch"] == 2
    assert body["linked_phone"]["is_active"] is True

    # Verify network_trace captured blind request & gateway response without raw phone number
    trace = body["network_trace"]
    assert trace is not None
    assert trace["gateway_request"]["path"] == "/api/gateway/v0.2/number-recycling/check"
    assert "phoneHash" in trace["gateway_request"]["body"]
    assert "phoneNumber" not in trace["gateway_request"]["body"]
    assert trace["gateway_response"]["body"]["phoneNumberRecycled"] is True
    assert trace["gateway_response"]["body"]["recommendedAction"] == "DECOUPLE_AND_NEW_PROFILE"

    # GET /me for Priya shows blank new account
    me_priya = client.get("/api/quicklife/me", headers={"Authorization": f"Bearer {body['session_token']}"})
    assert me_priya.status_code == 200
    assert me_priya.json()["addresses"] == []
    assert me_priya.json()["orders"] == []

    # Backup email alert sent to Arjun
    emails_res = client.get("/api/quicklife/emails")
    assert emails_res.status_code == 200
    emails = emails_res.json()["emails"]
    assert len(emails) == 1
    assert emails[0]["recipient_email"] == "arjun.mehta@example.com"
    assert "safely unlinked" in emails[0]["subject"].lower()

    # Arjun's immutable user_uuid, addresses, and orders are preserved; old session revoked
    with TestingSession() as db:
        old_link = (
            db.query(PhoneIdentityLink)
            .filter(PhoneIdentityLink.user_uuid == arjun_uuid)
            .one()
        )
        assert old_link.is_active is False
        assert old_link.unlinked_reason == "SIM_RECYCLED_EPOCH_MISMATCH"
        assert db.query(UserAddress).filter(UserAddress.user_uuid == arjun_uuid).count() == 2
        assert db.query(UserOrder).filter(UserOrder.user_uuid == arjun_uuid).count() == 4
        revoked_sess = (
            db.query(ActiveSession)
            .filter(ActiveSession.session_id == arjun_old_session)
            .one()
        )
        assert revoked_sess.is_revoked is True

    # Arjun can still recover his preserved account via backup_email + PIN 4829
    recover_res = client.post(
        "/api/quicklife/auth/verify-pin",
        json={
            "backup_email": "arjun.mehta@example.com",
            "pin": "4829",
            "device_name": "Arjun Laptop Web",
        },
    )
    assert recover_res.status_code == 200
    recover_data = recover_res.json()
    assert recover_data["step_up_verified"] is True
    assert recover_data["user"]["user_uuid"] == arjun_uuid
    assert len(recover_data["addresses"]) == 2
    assert len(recover_data["orders"]) == 4


def test_same_owner_reactivation_and_dormant_step_up_pin(db_and_client) -> None:
    """Same-owner reactivation succeeds without decoupling; 90d dormant login requires PIN step-up."""
    _TestingSession, client = db_and_client

    # Disconnect + advance 15 days + reactivate for Arjun Mehta
    assert client.post("/api/carrier/numbers/+919876543210/disconnect").status_code == 200
    assert client.post("/api/carrier/clock/advance", json={"days": 15}).status_code == 200
    assert client.post("/api/carrier/numbers/+919876543210/reactivate").status_code == 200

    # Login succeeds immediately with zero false lockout
    login_ok = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": "123456",
            "device_name": "OnePlus 12 (QuickLife Android v4.18)",
        },
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["account_status"] == "VERIFIED_SAME_OWNER_LOGIN"
    assert len(login_ok.json()["orders"]) == 4

    # Advance clock 95 days -> account is dormant, new device triggers step-up PIN challenge
    assert client.post("/api/carrier/clock/advance", json={"days": 95}).status_code == 200
    step_up_res = client.post(
        "/api/quicklife/auth/verify-otp",
        json={
            "phone_number": "+919876543210",
            "otp": "123456",
            "device_name": "Unrecognized Tablet",
        },
    )
    assert step_up_res.status_code == 200
    step_up_body = step_up_res.json()
    assert step_up_body["step_up_required"] is True
    assert step_up_body["challenge_type"] == "DORMANT_ACCOUNT_NEW_DEVICE"
    assert step_up_body["addresses"] == []
    assert step_up_body["orders"] == []

    # Wrong PIN -> 401
    bad_pin = client.post(
        "/api/quicklife/auth/verify-pin",
        json={
            "phone_number": "+919876543210",
            "pin": "9999",
            "device_name": "Unrecognized Tablet",
        },
    )
    assert bad_pin.status_code == 401

    # Correct PIN 4829 -> unlocks account
    good_pin = client.post(
        "/api/quicklife/auth/verify-pin",
        json={
            "phone_number": "+919876543210",
            "pin": "4829",
            "device_name": "Unrecognized Tablet",
        },
    )
    assert good_pin.status_code == 200
    assert good_pin.json()["step_up_verified"] is True
    assert len(good_pin.json()["orders"]) == 4
