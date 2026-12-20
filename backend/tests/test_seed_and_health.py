"""Verification tests for database schema, seed data, and FastAPI /health endpoint."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import (
    ActiveSession,
    AppUser,
    DailySalt,
    MnrlEvent,
    NumberStatus,
    PhoneIdentityLink,
    SimulatedClock,
    TelecomNumber,
    UserAddress,
    UserOrder,
)
from app.security import verify_pin
from main import app
from seed import seed_database


def _create_test_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def test_seed_data_integrity() -> None:
    """Verify seeded carrier and QuickLife decoupled identity tables."""
    SessionTesting = _create_test_session_factory()
    with SessionTesting() as db:
        counts = seed_database(db, reset=True)

        assert counts["telecom_numbers"] == 3
        assert counts["app_users"] == 1
        assert counts["user_addresses"] == 2
        assert counts["user_orders"] == 4
        assert counts["active_sessions"] == 1
        assert db.query(SimulatedClock).count() == 1
        assert db.query(DailySalt).count() == 1
        assert db.query(MnrlEvent).count() >= 2

        arjun_number = (
            db.query(TelecomNumber)
            .filter(TelecomNumber.e164_number == "+919876543210")
            .one()
        )
        assert arjun_number.current_subscriber_name == "Arjun Mehta"
        assert arjun_number.status == NumberStatus.ACTIVE
        assert arjun_number.ownership_epoch == 1
        assert arjun_number.disconnected_at is None

        arjun_user = (
            db.query(AppUser)
            .filter(AppUser.backup_email == "arjun.mehta@example.com")
            .one()
        )
        assert arjun_user.full_name == "Arjun Mehta"
        assert verify_pin("4829", arjun_user.security_pin_hash)
        assert not verify_pin("0000", arjun_user.security_pin_hash)

        link = (
            db.query(PhoneIdentityLink)
            .filter(PhoneIdentityLink.user_uuid == arjun_user.user_uuid)
            .one()
        )
        assert link.phone_number == "+919876543210"
        assert link.verified_epoch == 1
        assert link.is_active is True

        addresses = db.query(UserAddress).filter(UserAddress.user_uuid == arjun_user.user_uuid).all()
        assert {a.label for a in addresses} == {"Home", "Office"}
        assert any("Bengaluru" in a.full_address for a in addresses)

        orders = db.query(UserOrder).filter(UserOrder.user_uuid == arjun_user.user_uuid).all()
        assert len(orders) == 4

        sessions = db.query(ActiveSession).filter(ActiveSession.user_uuid == arjun_user.user_uuid).all()
        assert len(sessions) == 1
        assert sessions[0].is_revoked is False


def test_health_endpoint() -> None:
    """Verify GET /health returns expected metadata and counts."""
    SessionTesting = _create_test_session_factory()
    with SessionTesting() as db:
        seed_database(db, reset=True)

    def override_get_db():
        with SessionTesting() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get("/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["database_connected"] is True
        assert payload["telecom_numbers_count"] == 3
        assert payload["app_users_count"] == 1
        assert payload["simulated_time"] is not None
    finally:
        app.dependency_overrides.clear()
