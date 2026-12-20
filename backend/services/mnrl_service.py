"""Carrier lifecycle rules, simulated clock helpers, and Effective MNRL reconciliation."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import MnrlEvent, MnrlEventType, NumberStatus, SimulatedClock, TelecomNumber
from services.privacy_service import get_or_create_daily_salt, normalize_e164

QUARANTINE_WINDOW_DAYS = 90


class CarrierLifecycleError(ValueError):
    """Raised when an operation violates carrier SIM lifecycle or quarantine rules."""


@dataclass(frozen=True)
class EffectiveMnrlEntry:
    """Reconciled Effective MNRL entry for a number with an un-reactivated disconnect."""

    e164_number: str
    disconnected_at: datetime
    disconnected_epoch: int
    current_status: NumberStatus
    current_epoch: int


def _to_utc(dt: datetime) -> datetime:
    """Ensure datetimes read from SQLite or PostgreSQL are timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_sim_now(db: Session) -> datetime:
    """Return the current simulated clock timestamp in UTC, initializing if missing."""
    clock = db.query(SimulatedClock).filter(SimulatedClock.id == 1).first()
    if clock is None:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        clock = SimulatedClock(id=1, current_sim_time=now)
        db.add(clock)
        db.commit()
        db.refresh(clock)
    return _to_utc(clock.current_sim_time)


def advance_sim_days(db: Session, days: int) -> datetime:
    """Advance the single-row simulated clock forward by `days` and ensure daily salt exists."""
    if days < 0:
        raise ValueError("days must be non-negative when advancing simulated time.")

    clock = db.query(SimulatedClock).filter(SimulatedClock.id == 1).first()
    current_time = get_sim_now(db) if clock is None else _to_utc(clock.current_sim_time)
    new_time = current_time + timedelta(days=days)

    if clock is None:
        clock = SimulatedClock(id=1, current_sim_time=new_time)
        db.add(clock)
    else:
        clock.current_sim_time = new_time

    db.commit()
    db.refresh(clock)

    # Ensure a rotating salt exists for the new simulated date.
    get_or_create_daily_salt(db, new_time.date())
    return _to_utc(clock.current_sim_time)


def _get_telecom_number_or_raise(db: Session, e164_number: str) -> TelecomNumber:
    normalized = normalize_e164(e164_number)
    record = db.query(TelecomNumber).filter(TelecomNumber.e164_number == normalized).first()
    if record is None:
        raise CarrierLifecycleError(f"Telecom number {normalized} was not found.")
    return record


def disconnect_number(db: Session, e164_number: str) -> TelecomNumber:
    """Disconnect an ACTIVE number into DISCONNECTED_QUARANTINE and log an MNRL event."""
    record = _get_telecom_number_or_raise(db, e164_number)
    if record.status != NumberStatus.ACTIVE:
        raise CarrierLifecycleError(
            f"Cannot disconnect {record.e164_number}: current status is {record.status.value}."
        )

    sim_now = get_sim_now(db)
    record.status = NumberStatus.DISCONNECTED_QUARANTINE
    record.disconnected_at = sim_now

    db.add(
        MnrlEvent(
            e164_number=record.e164_number,
            event_type=MnrlEventType.DISCONNECTED,
            timestamp=sim_now,
            epoch_after=record.ownership_epoch,
        )
    )
    db.commit()
    db.refresh(record)
    return record


def reactivate_number(
    db: Session,
    e164_number: str,
    subscriber_name: str | None = None,
) -> TelecomNumber:
    """Reactivate a quarantined number for the SAME subscriber without changing ownership_epoch."""
    record = _get_telecom_number_or_raise(db, e164_number)
    if record.status != NumberStatus.DISCONNECTED_QUARANTINE:
        raise CarrierLifecycleError(
            f"Cannot reactivate {record.e164_number}: current status is {record.status.value}."
        )

    if subscriber_name is not None and record.current_subscriber_name is not None:
        if subscriber_name.strip().lower() != record.current_subscriber_name.strip().lower():
            raise CarrierLifecycleError(
                "Subscriber mismatch during reactivation; use reassign_number for a new owner."
            )

    sim_now = get_sim_now(db)
    record.status = NumberStatus.ACTIVE
    record.disconnected_at = None

    db.add(
        MnrlEvent(
            e164_number=record.e164_number,
            event_type=MnrlEventType.REACTIVATED,
            timestamp=sim_now,
            epoch_after=record.ownership_epoch,
        )
    )
    db.commit()
    db.refresh(record)
    return record


def reassign_number(
    db: Session,
    e164_number: str,
    new_subscriber_name: str,
    *,
    enforce_quarantine: bool = True,
) -> TelecomNumber:
    """Reassign a quarantined number to a NEW subscriber, incrementing ownership_epoch by 1."""
    cleaned_subscriber = new_subscriber_name.strip()
    if not cleaned_subscriber:
        raise CarrierLifecycleError("new_subscriber_name must be non-empty.")

    record = _get_telecom_number_or_raise(db, e164_number)
    if record.status != NumberStatus.DISCONNECTED_QUARANTINE:
        raise CarrierLifecycleError(
            f"Cannot reassign {record.e164_number}: must be in DISCONNECTED_QUARANTINE "
            f"(current status: {record.status.value})."
        )

    if (
        record.current_subscriber_name is not None
        and cleaned_subscriber.lower() == record.current_subscriber_name.strip().lower()
    ):
        raise CarrierLifecycleError(
            "Reassignment requires a new subscriber; use reactivate_number for the same owner."
        )

    sim_now = get_sim_now(db)
    if enforce_quarantine:
        if record.disconnected_at is None:
            raise CarrierLifecycleError(
                f"Cannot verify quarantine window for {record.e164_number}: disconnected_at is missing."
            )
        elapsed = sim_now - _to_utc(record.disconnected_at)
        if elapsed < timedelta(days=QUARANTINE_WINDOW_DAYS):
            elapsed_days = int(elapsed.total_seconds() // 86400)
            raise CarrierLifecycleError(
                f"Cannot reassign {record.e164_number}: 90-day quarantine window active "
                f"({elapsed_days}/{QUARANTINE_WINDOW_DAYS} days elapsed)."
            )

    record.ownership_epoch += 1
    record.epoch_started_at = sim_now
    record.disconnected_at = None
    record.status = NumberStatus.ACTIVE
    record.current_subscriber_name = cleaned_subscriber

    db.add(
        MnrlEvent(
            e164_number=record.e164_number,
            event_type=MnrlEventType.REASSIGNED,
            timestamp=sim_now,
            epoch_after=record.ownership_epoch,
        )
    )
    db.commit()
    db.refresh(record)
    return record


def get_effective_mnrl(db: Session) -> list[EffectiveMnrlEntry]:
    """
    Reconcile Effective MNRL:
    Numbers with a DISCONNECTED event that do NOT have a newer REACTIVATED event for the same owner.
    """
    events = (
        db.query(MnrlEvent)
        .order_by(MnrlEvent.timestamp.asc(), MnrlEvent.id.asc())
        .all()
    )

    events_by_number: dict[str, list[MnrlEvent]] = {}
    for event in events:
        events_by_number.setdefault(event.e164_number, []).append(event)

    numbers_by_e164 = {
        row.e164_number: row
        for row in db.query(TelecomNumber).all()
    }

    effective_entries: list[EffectiveMnrlEntry] = []
    for e164_number, num_events in events_by_number.items():
        latest_disconnect_idx: int | None = None
        for idx, ev in enumerate(num_events):
            if ev.event_type == MnrlEventType.DISCONNECTED:
                latest_disconnect_idx = idx

        if latest_disconnect_idx is None:
            continue

        disconnect_ev = num_events[latest_disconnect_idx]
        reactivated_by_same_owner = any(
            ev.event_type == MnrlEventType.REACTIVATED
            and ev.epoch_after == disconnect_ev.epoch_after
            for ev in num_events[latest_disconnect_idx + 1 :]
        )
        if reactivated_by_same_owner:
            continue

        telecom_row = numbers_by_e164.get(e164_number)
        effective_entries.append(
            EffectiveMnrlEntry(
                e164_number=e164_number,
                disconnected_at=_to_utc(disconnect_ev.timestamp),
                disconnected_epoch=disconnect_ev.epoch_after,
                current_status=telecom_row.status if telecom_row else NumberStatus.DISCONNECTED_QUARANTINE,
                current_epoch=telecom_row.ownership_epoch if telecom_row else disconnect_ev.epoch_after,
            )
        )

    effective_entries.sort(key=lambda entry: entry.disconnected_at, reverse=True)
    return effective_entries
