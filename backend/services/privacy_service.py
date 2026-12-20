"""Privacy-preserving phone hashing, daily rotating salts, and zero-PII gateway audit logging."""

from datetime import date, datetime, timezone
import hashlib
import re
import secrets

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import DailySalt, GatewayAuditLog, SimulatedClock

_E164_PATTERN = re.compile(r"^\+[1-9]\d{6,14}$")
_SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_HASH_PREFIX_LENGTH = 12


def normalize_e164(phone_number: str) -> str:
    """Normalize a phone string by stripping separators and validating E.164 format."""
    cleaned = re.sub(r"[\s\-()]+", "", phone_number.strip())
    if not _E164_PATTERN.match(cleaned):
        raise ValueError(f"Invalid E.164 phone number format: {phone_number!r}")
    return cleaned


def _to_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_or_create_daily_salt(db: Session, salt_date: date) -> DailySalt:
    """Fetch the rotating salt for `salt_date`, generating and persisting one if absent."""
    existing = db.query(DailySalt).filter(DailySalt.salt_date == salt_date).first()
    if existing is not None:
        return existing

    salt_record = DailySalt(salt_date=salt_date, salt_value=secrets.token_hex(32))
    db.add(salt_record)
    try:
        db.commit()
        db.refresh(salt_record)
        return salt_record
    except IntegrityError:
        db.rollback()
        fetched = db.query(DailySalt).filter(DailySalt.salt_date == salt_date).one()
        return fetched


def rotate_daily_salt(db: Session, salt_date: date) -> DailySalt:
    """Force-generate a fresh salt value for `salt_date` (useful for explicit salt rotation)."""
    existing = db.query(DailySalt).filter(DailySalt.salt_date == salt_date).first()
    new_value = secrets.token_hex(32)
    if existing is None:
        existing = DailySalt(salt_date=salt_date, salt_value=new_value)
        db.add(existing)
    else:
        existing.salt_value = new_value
    db.commit()
    db.refresh(existing)
    return existing


def compute_blind_phone_hash(
    e164_number: str,
    salt_date: date,
    db: Session | None = None,
    *,
    daily_salt: str | None = None,
) -> str:
    """Compute SHA-256(normalized_e164 + ':' + daily_salt) for a given salt date."""
    normalized = normalize_e164(e164_number)

    if daily_salt is not None:
        salt_value = daily_salt
    elif db is not None:
        salt_value = get_or_create_daily_salt(db, salt_date).salt_value
    else:
        with SessionLocal() as owned_db:
            salt_value = get_or_create_daily_salt(owned_db, salt_date).salt_value

    payload = f"{normalized}:{salt_value}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def record_gateway_audit_log(
    db: Session,
    *,
    blind_phone_hash: str,
    client_tier: str,
    specified_date: date,
    recycled_result: bool,
    privacy_mode: str = "DAILY_SALTED_SHA256",
    timestamp: datetime | None = None,
) -> GatewayAuditLog:
    """Persist a zero-PII audit log entry containing only the 12-char blind hash prefix."""
    normalized_hash = blind_phone_hash.strip().lower()
    if not _SHA256_HEX_PATTERN.match(normalized_hash):
        raise ValueError("Gateway audit logs require a valid 64-char SHA-256 blind hash; raw numbers are forbidden.")

    cleaned_tier = client_tier.strip()
    if not cleaned_tier:
        raise ValueError("client_tier must be a non-empty tier classification.")

    if timestamp is None:
        clock = db.query(SimulatedClock).first()
        timestamp = _to_utc(clock.current_sim_time) if clock else datetime.now(timezone.utc)
    else:
        timestamp = _to_utc(timestamp)

    entry = GatewayAuditLog(
        timestamp=timestamp,
        phone_hash_prefix=normalized_hash[:_HASH_PREFIX_LENGTH],
        client_tier=cleaned_tier,
        specified_date=specified_date,
        recycled_result=bool(recycled_result),
        privacy_mode=privacy_mode.strip(),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
