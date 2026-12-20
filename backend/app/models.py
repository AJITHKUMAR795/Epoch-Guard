"""SQLAlchemy ORM models for the Telecom/Carrier side and QuickLife Consumer App."""

from datetime import date, datetime
from decimal import Decimal
import enum
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class NumberStatus(str, enum.Enum):
    """Lifecycle states of a telecom MSISDN."""

    ACTIVE = "ACTIVE"
    DISCONNECTED_QUARANTINE = "DISCONNECTED_QUARANTINE"
    REASSIGNED = "REASSIGNED"


class MnrlEventType(str, enum.Enum):
    """Event types recorded in the Mobile Number Revocation List (MNRL)."""

    DISCONNECTED = "DISCONNECTED"
    REACTIVATED = "REACTIVATED"
    REASSIGNED = "REASSIGNED"


class ServiceType(str, enum.Enum):
    """QuickLife consumer order categories."""

    RIDE = "RIDE"
    GROCERY = "GROCERY"


# =============================================================================
# 1. Telecom / Carrier Side Tables
# =============================================================================


class TelecomNumber(Base):
    """Carrier subscriber directory tracking ownership epochs for each mobile number."""

    __tablename__ = "telecom_numbers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    e164_number: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    current_subscriber_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[NumberStatus] = mapped_column(
        SAEnum(NumberStatus, native_enum=False),
        nullable=False,
        default=NumberStatus.ACTIVE,
    )
    ownership_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    epoch_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MnrlEvent(Base):
    """Mobile Number Revocation List (MNRL) audit log of lifecycle transitions."""

    __tablename__ = "mnrl_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    e164_number: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    event_type: Mapped[MnrlEventType] = mapped_column(
        SAEnum(MnrlEventType, native_enum=False),
        nullable=False,
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    epoch_after: Mapped[int] = mapped_column(Integer, nullable=False)


class DailySalt(Base):
    """Daily rotating carrier salts used to blind phone numbers in privacy-preserving queries."""

    __tablename__ = "daily_salts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    salt_date: Mapped[date] = mapped_column(Date, unique=True, index=True, nullable=False)
    salt_value: Mapped[str] = mapped_column(String(128), nullable=False)


class SimulatedClock(Base):
    """Single-row simulation clock allowing instant 30/90-day time-travel in demos."""

    __tablename__ = "simulated_clock"
    __table_args__ = (CheckConstraint("id = 1", name="ck_simulated_clock_single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    current_sim_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# =============================================================================
# 2. Consumer App ("QuickLife") Decoupled Identity Tables
# =============================================================================


class AppUser(Base):
    """QuickLife user account keyed by an immutable UUID instead of a mutable phone number."""

    __tablename__ = "app_users"

    user_uuid: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    backup_email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    security_pin_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    phone_links: Mapped[list["PhoneIdentityLink"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    addresses: Mapped[list["UserAddress"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    orders: Mapped[list["UserOrder"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    sessions: Mapped[list["ActiveSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class PhoneIdentityLink(Base):
    """Epoch-bound mapping between an immutable QuickLife user_uuid and a phone number."""

    __tablename__ = "phone_identity_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_uuid: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_users.user_uuid", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    phone_number: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    unlinked_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user: Mapped["AppUser"] = relationship(back_populates="phone_links")


class UserAddress(Base):
    """Saved delivery or pickup addresses belonging to an immutable user_uuid."""

    __tablename__ = "user_addresses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_uuid: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_users.user_uuid", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    full_address: Mapped[str] = mapped_column(Text, nullable=False)

    user: Mapped["AppUser"] = relationship(back_populates="addresses")


class UserOrder(Base):
    """Recent QuickLife ride or grocery order history owned by user_uuid."""

    __tablename__ = "user_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_uuid: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_users.user_uuid", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    service_type: Mapped[ServiceType] = mapped_column(
        SAEnum(ServiceType, native_enum=False),
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped["AppUser"] = relationship(back_populates="orders")


class ActiveSession(Base):
    """Authenticated device sessions tied to user_uuid that can be revoked upon SIM recycling."""

    __tablename__ = "active_sessions"

    session_id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_uuid: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_users.user_uuid", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    device_name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    user: Mapped["AppUser"] = relationship(back_populates="sessions")


class EmailAlert(Base):
    """Outbox log for security notifications sent to users' backup email addresses."""

    __tablename__ = "email_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# =============================================================================
# 3. Privacy-Preserving Gateway Telemetry
# =============================================================================


class GatewayAuditLog(Base):
    """Zero-PII audit telemetry for verification gateway lookups (never stores raw MSISDNs)."""

    __tablename__ = "gateway_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    phone_hash_prefix: Mapped[str] = mapped_column(String(12), index=True, nullable=False)
    client_tier: Mapped[str] = mapped_column(String(60), nullable=False)
    specified_date: Mapped[date] = mapped_column(Date, nullable=False)
    recycled_result: Mapped[bool] = mapped_column(Boolean, nullable=False)
    privacy_mode: Mapped[str] = mapped_column(String(60), nullable=False)


class WebhookSubscriber(Base):
    """Consumer app webhook subscription receiving hashed SIM reassignment notices."""

    __tablename__ = "webhook_subscribers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    app_id: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    endpoint: Mapped[str] = mapped_column(String(255), nullable=False)
    client_tier: Mapped[str] = mapped_column(String(60), nullable=False, default="TIER_1_CONSUMER_APP")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class QuickLifeConfig(Base):
    """Single-row runtime security & privacy mode configuration for the QuickLife app."""

    __tablename__ = "quicklife_config"
    __table_args__ = (CheckConstraint("id = 1", name="ck_quicklife_config_single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    protection_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="EPOCHGUARD_PROTECTED",
    )
    privacy_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="BLIND_SALTED_HASH",
    )
