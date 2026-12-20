"""Pydantic v2 request and response schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import MnrlEventType, NumberStatus, ServiceType


class HealthResponse(BaseModel):
    """Payload returned by GET /health."""

    model_config = ConfigDict(from_attributes=True)

    status: str
    service: str
    version: str
    database_connected: bool
    database_backend: str
    simulated_time: datetime | None = None
    telecom_numbers_count: int
    app_users_count: int


# =============================================================================
# Carrier & Regulator Simulator Schemas (/api/carrier)
# =============================================================================


class CarrierNumberResponse(BaseModel):
    """Telecom subscriber & epoch state for a single E.164 mobile number."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    e164_number: str
    current_subscriber_name: str | None
    status: NumberStatus
    ownership_epoch: int
    epoch_started_at: datetime
    disconnected_at: datetime | None = None
    days_in_quarantine: int = 0
    simulated_current_time: datetime


class CarrierNumbersListResponse(BaseModel):
    """Response for GET /api/carrier/numbers."""

    simulated_current_time: datetime
    total: int
    numbers: list[CarrierNumberResponse]


class ReactivateNumberRequest(BaseModel):
    """Optional payload for POST /api/carrier/numbers/{e164_number}/reactivate."""

    subscriber_name: str | None = Field(default=None, min_length=1, max_length=120)


class ReassignNumberRequest(BaseModel):
    """Request payload for POST /api/carrier/numbers/{e164_number}/reassign."""

    new_subscriber_name: str = Field(..., min_length=1, max_length=120, examples=["Priya Nair"])
    force_bypass_90d: bool = Field(default=False)


class WebhookDeliveryResponse(BaseModel):
    """Webhook dispatch status triggered by number reassignment."""

    app_id: str
    endpoint: str
    status: str
    detail: dict[str, Any]


class ReassignNumberResponse(BaseModel):
    """Response for POST /api/carrier/numbers/{e164_number}/reassign."""

    number: CarrierNumberResponse
    quarantine_bypassed: bool = False
    warning: str | None = None
    triggered_webhooks: list[WebhookDeliveryResponse] = Field(default_factory=list)


class ClockAdvanceRequest(BaseModel):
    """Request payload for POST /api/carrier/clock/advance."""

    days: int = Field(..., ge=0, le=3650, examples=[30, 90])


class ClockAdvanceResponse(BaseModel):
    """Response for POST /api/carrier/clock/advance."""

    previous_sim_time: datetime
    current_sim_time: datetime
    advanced_days: int


class MnrlEventResponse(BaseModel):
    """Raw MNRL lifecycle audit event."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    e164_number: str
    event_type: MnrlEventType
    timestamp: datetime
    epoch_after: int


class EffectiveMnrlEntryResponse(BaseModel):
    """Active revocation in Effective MNRL."""

    e164_number: str
    disconnected_at: datetime
    disconnected_epoch: int
    current_status: NumberStatus
    current_epoch: int


class ClearedReactivationResponse(BaseModel):
    """Previous disconnection cleared by same-subscriber reactivation."""

    e164_number: str
    disconnected_at: datetime
    reactivated_at: datetime
    preserved_epoch: int


class EffectiveMnrlResponse(BaseModel):
    """Response for GET /api/carrier/mnrl/effective."""

    simulated_current_time: datetime
    effective_mnrl_count: int
    effective_mnrl: list[EffectiveMnrlEntryResponse]
    cleared_reactivations_count: int
    cleared_reactivations: list[ClearedReactivationResponse]
    raw_events: list[MnrlEventResponse]


class ResetDemoResponse(BaseModel):
    """Response for POST /api/carrier/reset-demo."""

    status: str
    message: str
    simulated_current_time: datetime
    seeded_counts: dict[str, int]


# =============================================================================
# EpochGuard Verification Gateway Schemas (/api/gateway, GSMA CAMARA v0.2.0)
# =============================================================================


class NumberRecyclingCheckRequest(BaseModel):
    """Supports Privacy-Preserving Blind Mode (phoneHash) and Standard CAMARA Mode (phoneNumber)."""

    phoneHash: str | None = Field(default=None, min_length=64, max_length=64)
    saltDate: date | None = Field(default=None)
    phoneNumber: str | None = Field(default=None, min_length=7, max_length=25)
    specifiedDate: datetime
    lastVerifiedEpoch: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_mode_fields(self) -> "NumberRecyclingCheckRequest":
        """Require exactly one identifier mode: phoneHash (Blind) or phoneNumber (Standard)."""
        has_hash = self.phoneHash is not None
        has_phone = self.phoneNumber is not None
        if has_hash == has_phone:
            raise ValueError(
                "Provide exactly one identifier: 'phoneHash' (Blind Mode) or 'phoneNumber' (Standard CAMARA Mode)."
            )
        if has_hash and self.phoneHash is not None:
            cleaned = self.phoneHash.strip().lower()
            if len(cleaned) != 64 or any(c not in "0123456789abcdef" for c in cleaned):
                raise ValueError("phoneHash must be a valid 64-character lowercase SHA-256 hex digest.")
            self.phoneHash = cleaned
        return self


class NumberRecyclingCheckResponse(BaseModel):
    """GSMA CAMARA v0.2.0-aligned response with EpochGuard MNRL & recommended action."""

    phoneNumberRecycled: bool
    inEffectiveMnrl: bool
    activeEpochStart: datetime
    privacyMode: Literal["BLIND_SALTED_HASH", "STANDARD_E164"]
    recommendedAction: Literal["ALLOW", "DECOUPLE_AND_NEW_PROFILE", "STEP_UP_CHALLENGE"]


class DailySaltResponse(BaseModel):
    """Response for GET /api/gateway/salt/today."""

    saltDate: date
    salt: str
    algorithm: str


class GatewayAuditLogItem(BaseModel):
    """Privacy-safe gateway lookup log entry for the live inspector."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime
    phone_hash_prefix: str
    client_tier: str
    specified_date: date
    recycled_result: bool
    privacy_mode: str


class GatewayAuditLogsResponse(BaseModel):
    """Response for GET /api/gateway/audit-logs."""

    total: int
    logs: list[GatewayAuditLogItem]


class WebhookRegisterRequest(BaseModel):
    """Request payload for POST /api/gateway/webhooks/register."""

    app_id: str = Field(..., min_length=2, max_length=80, examples=["quicklife"])
    endpoint: str = Field(..., min_length=1, max_length=255, examples=["/api/quicklife/webhooks/sim-recycled"])
    client_tier: str = Field(default="TIER_1_CONSUMER_APP", min_length=2, max_length=60)


class WebhookSubscriberResponse(BaseModel):
    """Response for POST /api/gateway/webhooks/register."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    app_id: str
    endpoint: str
    client_tier: str
    is_active: bool
    created_at: datetime


# =============================================================================
# QuickLife Consumer App Schemas (/api/quicklife)
# =============================================================================


class QuickLifeConfigResponse(BaseModel):
    """Current QuickLife protection and privacy configuration."""

    protection_mode: Literal["NAIVE_OTP", "EPOCHGUARD_PROTECTED"]
    privacy_mode: Literal["BLIND_SALTED_HASH", "STANDARD_E164"]


class QuickLifeConfigUpdateRequest(BaseModel):
    """Request payload to toggle QuickLife security or privacy modes."""

    protection_mode: Literal["NAIVE_OTP", "EPOCHGUARD_PROTECTED"] | None = None
    privacy_mode: Literal["BLIND_SALTED_HASH", "STANDARD_E164"] | None = None


class RequestOtpRequest(BaseModel):
    """Request payload for POST /api/quicklife/auth/request-otp."""

    phone_number: str = Field(..., min_length=7, max_length=25, examples=["+919876543210"])
    device_name: str = Field(default="Pixel 9 (QuickLife Android)", min_length=1, max_length=120)


class RequestOtpResponse(BaseModel):
    """Response containing simulated SMS dev_otp for demo popup."""

    phone_number: str
    device_name: str
    dev_otp: str
    message: str
    simulated_time: datetime


class VerifyOtpRequest(BaseModel):
    """Request payload for POST /api/quicklife/auth/verify-otp."""

    phone_number: str = Field(..., min_length=7, max_length=25, examples=["+919876543210"])
    otp: str = Field(..., min_length=4, max_length=10, examples=["123456"])
    device_name: str = Field(default="Pixel 9 (QuickLife Android)", min_length=1, max_length=120)


class VerifyPinRequest(BaseModel):
    """Fallback step-up challenge / backup recovery PIN verification request."""

    phone_number: str | None = Field(default=None, min_length=7, max_length=25)
    backup_email: str | None = Field(default=None, min_length=3, max_length=255)
    pin: str = Field(..., min_length=4, max_length=12, examples=["4829"])
    device_name: str = Field(default="Pixel 9 (QuickLife Android)", min_length=1, max_length=120)


class NotMyAccountRequest(BaseModel):
    """Optional payload for one-tap emergency account decoupling."""

    phone_number: str | None = Field(default=None, min_length=7, max_length=25)
    device_name: str = Field(default="Pixel 9 (QuickLife Android)", min_length=1, max_length=120)


class QuickLifeUserSchema(BaseModel):
    """Decoupled QuickLife user profile."""

    model_config = ConfigDict(from_attributes=True)

    user_uuid: str
    full_name: str
    backup_email: str
    created_at: datetime


class QuickLifeAddressSchema(BaseModel):
    """Saved QuickLife delivery/pickup address."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    full_address: str


class QuickLifeOrderSchema(BaseModel):
    """Recent QuickLife ride or grocery order."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    service_type: ServiceType
    summary: str
    amount_inr: Decimal
    created_at: datetime


class QuickLifePhoneLinkSchema(BaseModel):
    """Epoch-bound phone identity link metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    phone_number: str
    linked_at: datetime
    verified_epoch: int
    is_active: bool
    unlinked_reason: str | None = None


class QuickLifeSessionSchema(BaseModel):
    """Active device session metadata."""

    model_config = ConfigDict(from_attributes=True)

    session_id: str
    device_name: str
    created_at: datetime
    is_revoked: bool


class AuthOutcomeResponse(BaseModel):
    """Outcome of OTP login, step-up PIN verification, or one-tap decoupling."""

    protection_mode: str
    privacy_mode: str
    account_status: str
    security_breach_detected: bool = False
    decoupled_previous_owner: bool = False
    new_account_provisioned: bool = False
    backup_email_alert_sent: bool = False
    step_up_required: bool = False
    challenge_type: str | None = None
    step_up_verified: bool = False
    session_token: str | None = None
    user: QuickLifeUserSchema | None = None
    linked_phone: QuickLifePhoneLinkSchema | None = None
    addresses: list[QuickLifeAddressSchema] = Field(default_factory=list)
    orders: list[QuickLifeOrderSchema] = Field(default_factory=list)
    network_trace: dict[str, Any] | None = None
    message: str


class QuickLifeMeResponse(BaseModel):
    """Authenticated user profile, addresses, orders, and linked phone metadata."""

    session: QuickLifeSessionSchema
    user: QuickLifeUserSchema
    linked_phone: QuickLifePhoneLinkSchema | None = None
    addresses: list[QuickLifeAddressSchema] = Field(default_factory=list)
    orders: list[QuickLifeOrderSchema] = Field(default_factory=list)


class EmailAlertSchema(BaseModel):
    """Backup email security alert item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    recipient_email: str
    subject: str
    body: str
    created_at: datetime


class EmailAlertsListResponse(BaseModel):
    """Response for GET /api/quicklife/emails."""

    total: int
    emails: list[EmailAlertSchema]
