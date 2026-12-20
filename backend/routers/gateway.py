"""EpochGuard Verification Gateway modeled on GSMA CAMARA Number Recycling v0.2.0."""

from collections import defaultdict, deque
from datetime import datetime, timezone
import hmac
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import DailySalt, GatewayAuditLog, NumberStatus, TelecomNumber
from app.schemas import (
    DailySaltResponse,
    GatewayAuditLogItem,
    GatewayAuditLogsResponse,
    NumberRecyclingCheckRequest,
    NumberRecyclingCheckResponse,
    WebhookRegisterRequest,
    WebhookSubscriberResponse,
)
from services.mnrl_service import get_effective_mnrl, get_sim_now
from services.privacy_service import (
    compute_blind_phone_hash,
    get_or_create_daily_salt,
    normalize_e164,
    record_gateway_audit_log,
)
from services.webhook_service import upsert_webhook_subscriber

_ALLOWED_CLIENT_TIERS = {
    "TIER_1_CONSUMER_APP",
    "TIER_2_FINTECH",
    "TIER_3_ENTERPRISE",
    "INTERNAL_INSPECTOR",
}

_api_key_scheme = APIKeyHeader(name="X-EpochGuard-Key", auto_error=False)


class InMemoryRateLimiter:
    """Sliding-window in-memory rate limiter keyed by client API key + host."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int) -> None:
        """Record a request timestamp and raise HTTP 429 if the window quota is exceeded."""
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= max_requests:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Gateway rate limit exceeded. Please retry shortly.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets (useful in tests and demo resets)."""
        self._hits.clear()


rate_limiter = InMemoryRateLimiter(window_seconds=60)


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def verify_gateway_access(
    request: Request,
    x_epochguard_key: str | None = Security(_api_key_scheme),
    x_client_tier: str | None = Header(default=None, alias="X-Client-Tier"),
) -> str:
    """Validate X-EpochGuard-Key, enforce sliding-window rate limit, and resolve client_tier."""
    settings = get_settings()
    if not x_epochguard_key or not hmac.compare_digest(x_epochguard_key, settings.epochguard_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid X-EpochGuard-Key header.",
        )

    client_host = request.client.host if request.client else "unknown"
    rate_limiter.check(f"{x_epochguard_key}:{client_host}", settings.gateway_rate_limit_per_minute)

    if x_client_tier and x_client_tier.strip().upper() in _ALLOWED_CLIENT_TIERS:
        return x_client_tier.strip().upper()
    return "TIER_1_CONSUMER_APP"


router = APIRouter(
    prefix="/api/gateway",
    tags=["verification-gateway"],
)


def _resolve_telecom_record_blind(
    db: Session,
    *,
    phone_hash: str,
    salt_date,
    sim_today,
) -> TelecomNumber | None:
    """Resolve a blind SHA-256 phoneHash without receiving a raw MSISDN."""
    salt_row = db.query(DailySalt).filter(DailySalt.salt_date == salt_date).first()
    if salt_row is None:
        if salt_date == sim_today:
            salt_row = get_or_create_daily_salt(db, salt_date)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No rotating daily salt found for saltDate {salt_date.isoformat()}.",
            )

    for candidate in db.query(TelecomNumber).all():
        candidate_hash = compute_blind_phone_hash(
            candidate.e164_number,
            salt_date,
            db,
            daily_salt=salt_row.salt_value,
        )
        if hmac.compare_digest(candidate_hash, phone_hash):
            return candidate
    return None


@router.post("/v0.2/number-recycling/check", response_model=NumberRecyclingCheckResponse)
def check_number_recycling(
    payload: NumberRecyclingCheckRequest,
    client_tier: str = Depends(verify_gateway_access),
    db: Session = Depends(get_db),
) -> NumberRecyclingCheckResponse:
    """
    GSMA CAMARA Number Recycling v0.2.0-inspired verification endpoint.
    Supports Privacy-Preserving Blind Mode (phoneHash + saltDate) and Standard CAMARA Mode (phoneNumber).
    """
    sim_now = get_sim_now(db)
    sim_today = sim_now.date()

    if payload.phoneHash is not None:
        privacy_mode = "BLIND_SALTED_HASH"
        target_salt_date = payload.saltDate or sim_today
        record = _resolve_telecom_record_blind(
            db,
            phone_hash=payload.phoneHash,
            salt_date=target_salt_date,
            sim_today=sim_today,
        )
        audit_hash = payload.phoneHash
    else:
        privacy_mode = "STANDARD_E164"
        try:
            normalized = normalize_e164(payload.phoneNumber or "")
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        record = db.query(TelecomNumber).filter(TelecomNumber.e164_number == normalized).first()
        # Hash locally before logging so raw phone numbers never enter gateway_audit_logs.
        audit_hash = compute_blind_phone_hash(normalized, sim_today, db)

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No telecom subscription record found for the supplied identifier.",
        )

    specified_dt = _to_utc(payload.specifiedDate)
    epoch_start_dt = _to_utc(record.epoch_started_at)

    effective_mnrl = get_effective_mnrl(db)
    effective_by_number = {entry.e164_number: entry for entry in effective_mnrl}
    mnrl_entry = effective_by_number.get(record.e164_number)

    currently_quarantined_in_mnrl = (
        mnrl_entry is not None and record.status == NumberStatus.DISCONNECTED_QUARANTINE
    )
    epoch_changed = (
        payload.lastVerifiedEpoch is not None and record.ownership_epoch != payload.lastVerifiedEpoch
    )
    epoch_started_after_specified = epoch_start_dt > specified_dt

    phone_recycled = epoch_changed or epoch_started_after_specified
    if phone_recycled:
        recommended_action = "DECOUPLE_AND_NEW_PROFILE"
    elif currently_quarantined_in_mnrl:
        recommended_action = "STEP_UP_CHALLENGE"
    else:
        recommended_action = "ALLOW"

    record_gateway_audit_log(
        db,
        blind_phone_hash=audit_hash,
        client_tier=client_tier,
        specified_date=specified_dt.date(),
        recycled_result=phone_recycled,
        privacy_mode=privacy_mode,
        timestamp=sim_now,
    )

    return NumberRecyclingCheckResponse(
        phoneNumberRecycled=phone_recycled,
        inEffectiveMnrl=currently_quarantined_in_mnrl,
        activeEpochStart=epoch_start_dt,
        privacyMode=privacy_mode,
        recommendedAction=recommended_action,
    )


@router.get("/salt/today", response_model=DailySaltResponse)
def get_today_salt(
    _client_tier: str = Depends(verify_gateway_access),
    db: Session = Depends(get_db),
) -> DailySaltResponse:
    """Return today's rotating salt and saltDate so apps can blind-hash numbers locally."""
    sim_today = get_sim_now(db).date()
    salt_row = get_or_create_daily_salt(db, sim_today)
    return DailySaltResponse(
        saltDate=salt_row.salt_date,
        salt=salt_row.salt_value,
        algorithm="SHA-256(normalized_e164 + ':' + salt)",
    )


@router.get("/audit-logs", response_model=GatewayAuditLogsResponse)
def list_gateway_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _client_tier: str = Depends(verify_gateway_access),
    db: Session = Depends(get_db),
) -> GatewayAuditLogsResponse:
    """Return privacy-safe gateway lookup logs (12-char hash prefix only) for live inspection."""
    rows = (
        db.query(GatewayAuditLog)
        .order_by(GatewayAuditLog.timestamp.desc(), GatewayAuditLog.id.desc())
        .limit(limit)
        .all()
    )
    items = [
        GatewayAuditLogItem(
            id=row.id,
            timestamp=_to_utc(row.timestamp),
            phone_hash_prefix=row.phone_hash_prefix,
            client_tier=row.client_tier,
            specified_date=row.specified_date,
            recycled_result=row.recycled_result,
            privacy_mode=row.privacy_mode,
        )
        for row in rows
    ]
    return GatewayAuditLogsResponse(total=len(items), logs=items)


@router.post(
    "/webhooks/register",
    response_model=WebhookSubscriberResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_webhook_subscriber(
    payload: WebhookRegisterRequest,
    _client_tier: str = Depends(verify_gateway_access),
    db: Session = Depends(get_db),
) -> WebhookSubscriberResponse:
    """Register a consumer app webhook to receive hashed SIM reassignment revocation notices."""
    sim_now = get_sim_now(db)
    subscriber = upsert_webhook_subscriber(
        db,
        app_id=payload.app_id,
        endpoint=payload.endpoint,
        client_tier=payload.client_tier,
        created_at=sim_now,
    )
    return WebhookSubscriberResponse(
        id=subscriber.id,
        app_id=subscriber.app_id,
        endpoint=subscriber.endpoint,
        client_tier=subscriber.client_tier,
        is_active=subscriber.is_active,
        created_at=_to_utc(subscriber.created_at),
    )
