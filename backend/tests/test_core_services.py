"""Unit tests for privacy_service and mnrl_service."""

from datetime import timedelta
import hashlib

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import (
    DailySalt,
    GatewayAuditLog,
    MnrlEvent,
    MnrlEventType,
    NumberStatus,
    TelecomNumber,
)
from seed import seed_database
from services.mnrl_service import (
    CarrierLifecycleError,
    advance_sim_days,
    disconnect_number,
    get_effective_mnrl,
    get_sim_now,
    reactivate_number,
    reassign_number,
)
from services.privacy_service import (
    compute_blind_phone_hash,
    get_or_create_daily_salt,
    normalize_e164,
    record_gateway_audit_log,
    rotate_daily_salt,
)


@pytest.fixture()
def db_session():
    """Provide an isolated in-memory SQLite DB seeded with Indian demo data."""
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
        yield db


def test_salted_hashing_consistency_and_daily_rotation(db_session) -> None:
    """Verify E.164 normalization, SHA-256 formula consistency, and daily salt rotation."""
    sim_today = get_sim_now(db_session).date()
    sim_tomorrow = sim_today + timedelta(days=1)

    salt_today = get_or_create_daily_salt(db_session, sim_today)
    old_salt_value = salt_today.salt_value
    hash_1 = compute_blind_phone_hash("+919876543210", sim_today, db_session)
    hash_2 = compute_blind_phone_hash("+91 98765-43210", sim_today, db_session)

    expected = hashlib.sha256(f"+919876543210:{old_salt_value}".encode("utf-8")).hexdigest()
    assert normalize_e164(" +91 (98765)-43210 ") == "+919876543210"
    assert hash_1 == expected
    assert hash_2 == expected
    assert len(hash_1) == 64

    # Advancing to the next day generates a distinct salt and distinct blind hash.
    salt_tomorrow = get_or_create_daily_salt(db_session, sim_tomorrow)
    assert salt_tomorrow.salt_value != old_salt_value
    hash_tomorrow = compute_blind_phone_hash("+919876543210", sim_tomorrow, db_session)
    assert hash_tomorrow != hash_1

    # Explicit rotation on the same date changes the salt and blind hash.
    rotated_salt = rotate_daily_salt(db_session, sim_today)
    assert rotated_salt.salt_value != old_salt_value
    hash_after_rotation = compute_blind_phone_hash("+919876543210", sim_today, db_session)
    assert hash_after_rotation != hash_1
    assert db_session.query(DailySalt).count() == 2


def test_gateway_audit_log_never_stores_raw_phone_numbers(db_session) -> None:
    """Verify gateway_audit_logs records only the 12-char blind hash prefix and non-PII fields."""
    sim_today = get_sim_now(db_session).date()
    blind_hash = compute_blind_phone_hash("+919876543210", sim_today, db_session)

    entry = record_gateway_audit_log(
        db_session,
        blind_phone_hash=blind_hash,
        client_tier="TIER_1_CONSUMER_APP",
        specified_date=sim_today - timedelta(days=30),
        recycled_result=False,
        privacy_mode="DAILY_SALTED_SHA256",
    )

    stored = db_session.query(GatewayAuditLog).filter(GatewayAuditLog.id == entry.id).one()
    assert stored.phone_hash_prefix == blind_hash[:12]
    assert len(stored.phone_hash_prefix) == 12
    assert stored.client_tier == "TIER_1_CONSUMER_APP"
    assert stored.recycled_result is False
    assert stored.privacy_mode == "DAILY_SALTED_SHA256"
    assert "9876543210" not in stored.phone_hash_prefix

    with pytest.raises(ValueError):
        record_gateway_audit_log(
            db_session,
            blind_phone_hash="+919876543210",
            client_tier="TIER_1_CONSUMER_APP",
            specified_date=sim_today,
            recycled_result=False,
        )


def test_reactivation_removes_from_effective_mnrl_without_changing_epoch(db_session) -> None:
    """Disconnecting adds to Effective MNRL; same-subscriber reactivation removes it at same epoch."""
    number = "+919876543210"
    initial = db_session.query(TelecomNumber).filter(TelecomNumber.e164_number == number).one()
    assert initial.ownership_epoch == 1
    assert number not in {entry.e164_number for entry in get_effective_mnrl(db_session)}

    # Step 1: Disconnect Arjun Mehta's number into quarantine.
    disconnected = disconnect_number(db_session, number)
    assert disconnected.status == NumberStatus.DISCONNECTED_QUARANTINE
    assert disconnected.disconnected_at is not None
    assert disconnected.ownership_epoch == 1

    effective_after_disconnect = {entry.e164_number for entry in get_effective_mnrl(db_session)}
    assert number in effective_after_disconnect

    # Step 2: Advance 15 days (within quarantine) and reactivate for the SAME subscriber.
    advance_sim_days(db_session, 15)
    reactivated = reactivate_number(db_session, number, subscriber_name="Arjun Mehta")
    assert reactivated.status == NumberStatus.ACTIVE
    assert reactivated.disconnected_at is None
    assert reactivated.ownership_epoch == 1
    assert reactivated.current_subscriber_name == "Arjun Mehta"

    effective_after_reactivate = {entry.e164_number for entry in get_effective_mnrl(db_session)}
    assert number not in effective_after_reactivate

    latest_event = (
        db_session.query(MnrlEvent)
        .filter(MnrlEvent.e164_number == number)
        .order_by(MnrlEvent.id.desc())
        .first()
    )
    assert latest_event is not None
    assert latest_event.event_type == MnrlEventType.REACTIVATED
    assert latest_event.epoch_after == 1


def test_reassignment_enforces_quarantine_and_increments_epoch(db_session) -> None:
    """Reassignment after 90-day quarantine increments ownership_epoch and updates epoch_started_at."""
    number = "+919876543210"
    disconnect_number(db_session, number)

    # At day 30, 90-day quarantine must block reassignment.
    advance_sim_days(db_session, 30)
    with pytest.raises(CarrierLifecycleError, match="90-day quarantine"):
        reassign_number(db_session, number, "Kavya Iyer")

    # Advance remaining 60 days (total 90 days) -> reassignment succeeds.
    sim_reassigned_at = advance_sim_days(db_session, 60)
    reassigned = reassign_number(db_session, number, "Kavya Iyer")

    assert reassigned.status == NumberStatus.ACTIVE
    assert reassigned.ownership_epoch == 2
    assert reassigned.current_subscriber_name == "Kavya Iyer"
    assert reassigned.disconnected_at is None
    assert reassigned.epoch_started_at.replace(tzinfo=None) == sim_reassigned_at.replace(tzinfo=None)

    latest_event = (
        db_session.query(MnrlEvent)
        .filter(MnrlEvent.e164_number == number)
        .order_by(MnrlEvent.id.desc())
        .first()
    )
    assert latest_event is not None
    assert latest_event.event_type == MnrlEventType.REASSIGNED
    assert latest_event.epoch_after == 2

    # Un-reactivated disconnect for epoch 1 remains reflected in Effective MNRL.
    assert number in {entry.e164_number for entry in get_effective_mnrl(db_session)}
