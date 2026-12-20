"""Telecom Carrier & Regulator Simulator REST API mounted under /api/carrier."""

from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MnrlEvent, MnrlEventType, NumberStatus, TelecomNumber
from app.schemas import (
    CarrierNumberResponse,
    CarrierNumbersListResponse,
    ClearedReactivationResponse,
    ClockAdvanceRequest,
    ClockAdvanceResponse,
    EffectiveMnrlEntryResponse,
    EffectiveMnrlResponse,
    MnrlEventResponse,
    ReactivateNumberRequest,
    ReassignNumberRequest,
    ReassignNumberResponse,
    ResetDemoResponse,
    WebhookDeliveryResponse,
)
from seed import seed_database
from services.mnrl_service import (
    QUARANTINE_WINDOW_DAYS,
    CarrierLifecycleError,
    advance_sim_days,
    disconnect_number,
    get_effective_mnrl,
    get_sim_now,
    reactivate_number,
    reassign_number,
)
from services.privacy_service import normalize_e164
from services.webhook_service import dispatch_reassignment_webhooks

router = APIRouter(prefix="/api/carrier", tags=["carrier-simulator"])


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _compute_days_in_quarantine(record: TelecomNumber, sim_now: datetime) -> int:
    if record.status != NumberStatus.DISCONNECTED_QUARANTINE or record.disconnected_at is None:
        return 0
    elapsed = sim_now - _to_utc(record.disconnected_at)
    return max(0, int(elapsed.total_seconds() // 86400))


def _serialize_number(record: TelecomNumber, sim_now: datetime) -> CarrierNumberResponse:
    return CarrierNumberResponse(
        id=record.id,
        e164_number=record.e164_number,
        current_subscriber_name=record.current_subscriber_name,
        status=record.status,
        ownership_epoch=record.ownership_epoch,
        epoch_started_at=_to_utc(record.epoch_started_at),
        disconnected_at=_to_utc(record.disconnected_at) if record.disconnected_at else None,
        days_in_quarantine=_compute_days_in_quarantine(record, sim_now),
        simulated_current_time=sim_now,
    )


def _raise_http_for_lifecycle_error(exc: ValueError) -> None:
    message = str(exc)
    if "not found" in message.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message) from exc
    if "invalid e.164" in message.lower():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message) from exc
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message) from exc


def _collect_cleared_reactivations(raw_events: list[MnrlEvent]) -> list[ClearedReactivationResponse]:
    """Identify DISCONNECTED events that were cleared by a same-epoch REACTIVATED event."""
    events_by_number: dict[str, list[MnrlEvent]] = {}
    for event in sorted(raw_events, key=lambda ev: (_to_utc(ev.timestamp), ev.id)):
        events_by_number.setdefault(event.e164_number, []).append(event)

    cleared: list[ClearedReactivationResponse] = []
    for e164_number, num_events in events_by_number.items():
        pending_disconnect: MnrlEvent | None = None
        for ev in num_events:
            if ev.event_type == MnrlEventType.DISCONNECTED:
                pending_disconnect = ev
            elif (
                ev.event_type == MnrlEventType.REACTIVATED
                and pending_disconnect is not None
                and ev.epoch_after == pending_disconnect.epoch_after
            ):
                cleared.append(
                    ClearedReactivationResponse(
                        e164_number=e164_number,
                        disconnected_at=_to_utc(pending_disconnect.timestamp),
                        reactivated_at=_to_utc(ev.timestamp),
                        preserved_epoch=ev.epoch_after,
                    )
                )
                pending_disconnect = None
            elif ev.event_type == MnrlEventType.REASSIGNED:
                pending_disconnect = None

    cleared.sort(key=lambda item: item.reactivated_at, reverse=True)
    return cleared


@router.get("/numbers", response_model=CarrierNumbersListResponse)
def list_carrier_numbers(db: Session = Depends(get_db)) -> CarrierNumbersListResponse:
    """Return all SIM numbers, subscriber info, status, epoch, and quarantine age."""
    sim_now = get_sim_now(db)
    records = db.query(TelecomNumber).order_by(TelecomNumber.id.asc()).all()
    return CarrierNumbersListResponse(
        simulated_current_time=sim_now,
        total=len(records),
        numbers=[_serialize_number(record, sim_now) for record in records],
    )


@router.post("/numbers/{e164_number}/disconnect", response_model=CarrierNumberResponse)
def api_disconnect_number(e164_number: str, db: Session = Depends(get_db)) -> CarrierNumberResponse:
    """Move an ACTIVE SIM into DISCONNECTED_QUARANTINE and append a DISCONNECTED MNRL event."""
    try:
        record = disconnect_number(db, e164_number)
    except (CarrierLifecycleError, ValueError) as exc:
        _raise_http_for_lifecycle_error(exc)
    sim_now = get_sim_now(db)
    return _serialize_number(record, sim_now)


@router.post("/numbers/{e164_number}/reactivate", response_model=CarrierNumberResponse)
def api_reactivate_number(
    e164_number: str,
    payload: ReactivateNumberRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> CarrierNumberResponse:
    """Reactivate a quarantined SIM for the original subscriber while preserving ownership_epoch."""
    try:
        record = reactivate_number(
            db,
            e164_number,
            subscriber_name=payload.subscriber_name if payload else None,
        )
    except (CarrierLifecycleError, ValueError) as exc:
        _raise_http_for_lifecycle_error(exc)
    sim_now = get_sim_now(db)
    return _serialize_number(record, sim_now)


@router.post("/numbers/{e164_number}/reassign", response_model=ReassignNumberResponse)
def api_reassign_number(
    e164_number: str,
    payload: ReassignNumberRequest,
    db: Session = Depends(get_db),
) -> ReassignNumberResponse:
    """
    Reassign a quarantined SIM to a new subscriber, incrementing ownership_epoch.
    Enforces the 90-day quarantine window unless force_bypass_90d=true (returns a warning flag).
    """
    sim_now = get_sim_now(db)
    days_before = 0
    try:
        normalized = normalize_e164(e164_number)
        existing = db.query(TelecomNumber).filter(TelecomNumber.e164_number == normalized).first()
        if existing is not None:
            days_before = _compute_days_in_quarantine(existing, sim_now)

        record = reassign_number(
            db,
            e164_number,
            payload.new_subscriber_name,
            enforce_quarantine=not payload.force_bypass_90d,
        )
    except (CarrierLifecycleError, ValueError) as exc:
        _raise_http_for_lifecycle_error(exc)

    quarantine_bypassed = payload.force_bypass_90d and days_before < QUARANTINE_WINDOW_DAYS
    warning_msg = (
        f"WARNING: 90-day quarantine bypassed early ({days_before}/{QUARANTINE_WINDOW_DAYS} days elapsed)."
        if quarantine_bypassed
        else None
    )

    deliveries = dispatch_reassignment_webhooks(
        db,
        e164_number=record.e164_number,
        new_epoch=record.ownership_epoch,
        epoch_started_at=_to_utc(record.epoch_started_at),
        sim_now=sim_now,
    )

    return ReassignNumberResponse(
        number=_serialize_number(record, sim_now),
        quarantine_bypassed=quarantine_bypassed,
        warning=warning_msg,
        triggered_webhooks=[WebhookDeliveryResponse(**item) for item in deliveries],
    )


@router.post("/clock/advance", response_model=ClockAdvanceResponse)
def api_advance_clock(
    payload: ClockAdvanceRequest,
    db: Session = Depends(get_db),
) -> ClockAdvanceResponse:
    """Fast-forward simulated carrier time by N days (e.g., 30 or 90)."""
    previous_time = get_sim_now(db)
    current_time = advance_sim_days(db, payload.days)
    return ClockAdvanceResponse(
        previous_sim_time=previous_time,
        current_sim_time=current_time,
        advanced_days=payload.days,
    )


@router.get("/mnrl/effective", response_model=EffectiveMnrlResponse)
def api_effective_mnrl(db: Session = Depends(get_db)) -> EffectiveMnrlResponse:
    """Return live Effective MNRL revocations, cleared reactivations, and raw MNRL events."""
    sim_now = get_sim_now(db)
    effective_entries = get_effective_mnrl(db)
    raw_events = (
        db.query(MnrlEvent)
        .order_by(MnrlEvent.timestamp.desc(), MnrlEvent.id.desc())
        .all()
    )
    cleared = _collect_cleared_reactivations(raw_events)

    return EffectiveMnrlResponse(
        simulated_current_time=sim_now,
        effective_mnrl_count=len(effective_entries),
        effective_mnrl=[
            EffectiveMnrlEntryResponse(
                e164_number=entry.e164_number,
                disconnected_at=entry.disconnected_at,
                disconnected_epoch=entry.disconnected_epoch,
                current_status=entry.current_status,
                current_epoch=entry.current_epoch,
            )
            for entry in effective_entries
        ],
        cleared_reactivations_count=len(cleared),
        cleared_reactivations=cleared,
        raw_events=[
            MnrlEventResponse(
                id=ev.id,
                e164_number=ev.e164_number,
                event_type=ev.event_type,
                timestamp=_to_utc(ev.timestamp),
                epoch_after=ev.epoch_after,
            )
            for ev in raw_events
        ],
    )


@router.post("/reset-demo", response_model=ResetDemoResponse)
def api_reset_demo(db: Session = Depends(get_db)) -> ResetDemoResponse:
    """Wipe and cleanly re-seed the entire database back to Day 0 for demo replay."""
    counts = seed_database(db, reset=True)
    sim_now = get_sim_now(db)
    return ResetDemoResponse(
        status="reset",
        message="EpochGuard database wiped and re-seeded to Day 0 demo state.",
        simulated_current_time=sim_now,
        seeded_counts=counts,
    )
