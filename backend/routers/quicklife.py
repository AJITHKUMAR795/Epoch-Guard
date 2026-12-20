"""Mock QuickLife consumer app backend (rides & groceries) mounted under /api/quicklife."""

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any
import uuid

from fastapi import APIRouter, Body, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    ActiveSession,
    AppUser,
    EmailAlert,
    NumberStatus,
    PhoneIdentityLink,
    QuickLifeConfig,
    TelecomNumber,
    UserAddress,
    UserOrder,
)
from app.schemas import (
    AuthOutcomeResponse,
    EmailAlertSchema,
    EmailAlertsListResponse,
    NotMyAccountRequest,
    NumberRecyclingCheckRequest,
    QuickLifeAddressSchema,
    QuickLifeConfigResponse,
    QuickLifeConfigUpdateRequest,
    QuickLifeMeResponse,
    QuickLifeOrderSchema,
    QuickLifePhoneLinkSchema,
    QuickLifeSessionSchema,
    QuickLifeUserSchema,
    RequestOtpRequest,
    RequestOtpResponse,
    VerifyOtpRequest,
    VerifyPinRequest,
)
from app.security import hash_pin, verify_pin
from routers.gateway import check_number_recycling, get_today_salt
from services.mnrl_service import get_sim_now
from services.privacy_service import compute_blind_phone_hash, normalize_e164

DEMO_OTP_CODE = "123456"
DORMANT_DAYS_THRESHOLD = 90

router = APIRouter(prefix="/api/quicklife", tags=["quicklife-consumer-app"])


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _get_or_create_config(db: Session) -> QuickLifeConfig:
    config = db.query(QuickLifeConfig).filter(QuickLifeConfig.id == 1).first()
    if config is None:
        config = QuickLifeConfig(
            id=1,
            protection_mode="EPOCHGUARD_PROTECTED",
            privacy_mode="BLIND_SALTED_HASH",
        )
        db.add(config)
        db.commit()
        db.refresh(config)
    return config


def _extract_session_token(
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
) -> str | None:
    if x_session_token:
        return x_session_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def _get_active_session_or_401(db: Session, token: str | None) -> ActiveSession:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing session token (provide Authorization: Bearer <token> or X-Session-Token).",
        )
    session_row = db.query(ActiveSession).filter(ActiveSession.session_id == token).first()
    if session_row is None or session_row.is_revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or has been revoked for security.",
        )
    return session_row


def _serialize_user(user: AppUser) -> QuickLifeUserSchema:
    return QuickLifeUserSchema(
        user_uuid=user.user_uuid,
        full_name=user.full_name,
        backup_email=user.backup_email,
        created_at=_to_utc(user.created_at),
    )


def _serialize_link(link: PhoneIdentityLink | None) -> QuickLifePhoneLinkSchema | None:
    if link is None:
        return None
    return QuickLifePhoneLinkSchema(
        id=link.id,
        phone_number=link.phone_number,
        linked_at=_to_utc(link.linked_at),
        verified_epoch=link.verified_epoch,
        is_active=link.is_active,
        unlinked_reason=link.unlinked_reason,
    )


def _load_user_assets(
    db: Session, user_uuid: str
) -> tuple[list[QuickLifeAddressSchema], list[QuickLifeOrderSchema]]:
    addresses = (
        db.query(UserAddress)
        .filter(UserAddress.user_uuid == user_uuid)
        .order_by(UserAddress.id.asc())
        .all()
    )
    orders = (
        db.query(UserOrder)
        .filter(UserOrder.user_uuid == user_uuid)
        .order_by(UserOrder.created_at.desc(), UserOrder.id.desc())
        .all()
    )
    return (
        [QuickLifeAddressSchema.model_validate(addr) for addr in addresses],
        [
            QuickLifeOrderSchema(
                id=order.id,
                service_type=order.service_type,
                summary=order.summary,
                amount_inr=order.amount_inr,
                created_at=_to_utc(order.created_at),
            )
            for order in orders
        ],
    )


def _create_session(db: Session, user_uuid: str, device_name: str, sim_now: datetime) -> ActiveSession:
    session_row = ActiveSession(
        session_id=str(uuid.uuid4()),
        user_uuid=user_uuid,
        device_name=device_name.strip(),
        created_at=sim_now,
        is_revoked=False,
    )
    db.add(session_row)
    db.flush()
    return session_row


def _decouple_old_owner_and_notify(
    db: Session,
    *,
    old_link: PhoneIdentityLink,
    unlinked_reason: str,
    sim_now: datetime,
) -> AppUser:
    """Safely unlink phone from old owner without deleting their immutable user_uuid or history."""
    old_user = db.query(AppUser).filter(AppUser.user_uuid == old_link.user_uuid).one()
    old_link.is_active = False
    old_link.unlinked_reason = unlinked_reason

    # Revoke all active sessions tied to the previous owner's account for safety.
    (
        db.query(ActiveSession)
        .filter(ActiveSession.user_uuid == old_user.user_uuid, ActiveSession.is_revoked.is_(False))
        .update({ActiveSession.is_revoked: True}, synchronize_session=False)
    )

    alert = EmailAlert(
        recipient_email=old_user.backup_email,
        subject="QuickLife Security Alert: Your mobile number was safely unlinked",
        body=(
            f"Hi {old_user.full_name},\n\n"
            f"EpochGuard detected that mobile number {old_link.phone_number} experienced a SIM "
            f"lifecycle change ({unlinked_reason}). To protect your privacy, QuickLife automatically "
            f"unlinked this number from your account, revoked active device sessions, and preserved "
            f"your saved addresses and order history under your immutable account ID.\n\n"
            f"You can regain access anytime using your backup email ({old_user.backup_email}) "
            f"and your QuickLife Security PIN.\n\n— QuickLife Trust & Safety"
        ),
        created_at=sim_now,
    )
    db.add(alert)
    db.flush()
    return old_user


def _provision_blank_user_with_link(
    db: Session,
    *,
    phone_number: str,
    device_name: str,
    sim_now: datetime,
) -> tuple[AppUser, PhoneIdentityLink, ActiveSession]:
    """Provision a brand-new, empty QuickLife user_uuid bound to the current carrier epoch."""
    telecom_row = db.query(TelecomNumber).filter(TelecomNumber.e164_number == phone_number).first()
    active_epoch = telecom_row.ownership_epoch if telecom_row is not None else 1

    new_uuid = str(uuid.uuid4())
    new_user = AppUser(
        user_uuid=new_uuid,
        full_name="New QuickLife User",
        backup_email=f"pending-{new_uuid[:8]}@quicklife.local",
        security_pin_hash=hash_pin(secrets.token_hex(8)),
        created_at=sim_now,
    )
    db.add(new_user)
    db.flush()

    new_link = PhoneIdentityLink(
        user_uuid=new_uuid,
        phone_number=phone_number,
        linked_at=sim_now,
        verified_epoch=active_epoch,
        is_active=True,
        unlinked_reason=None,
    )
    db.add(new_link)
    db.flush()

    new_session = _create_session(db, new_uuid, device_name, sim_now)
    return new_user, new_link, new_session


def _is_dormant_new_device(
    db: Session,
    *,
    user_uuid: str,
    device_name: str,
    sim_now: datetime,
) -> bool:
    """Detect a dormant account (>=90 days inactive) accessed from an unseen device."""
    sessions = db.query(ActiveSession).filter(ActiveSession.user_uuid == user_uuid).all()
    known_devices = {s.device_name.strip().lower() for s in sessions}
    if device_name.strip().lower() in known_devices:
        return False

    latest_order = (
        db.query(UserOrder)
        .filter(UserOrder.user_uuid == user_uuid)
        .order_by(UserOrder.created_at.desc())
        .first()
    )
    timestamps = [_to_utc(s.created_at) for s in sessions]
    if latest_order is not None:
        timestamps.append(_to_utc(latest_order.created_at))
    if not timestamps:
        return False

    last_activity = max(timestamps)
    return (sim_now - last_activity) >= timedelta(days=DORMANT_DAYS_THRESHOLD)


def _call_gateway_with_trace(
    db: Session,
    *,
    phone_number: str,
    privacy_mode: str,
    specified_date: datetime,
    last_verified_epoch: int | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Call EpochGuard verification gateway and capture the exact request/response trace."""
    masked_key = get_settings().epochguard_api_key[:8] + "***"
    trace: dict[str, Any] = {}

    if privacy_mode == "BLIND_SALTED_HASH":
        salt_resp = get_today_salt(_client_tier="TIER_1_CONSUMER_APP", db=db)
        phone_hash = compute_blind_phone_hash(
            phone_number,
            salt_resp.saltDate,
            db,
            daily_salt=salt_resp.salt,
        )
        req_model = NumberRecyclingCheckRequest(
            phoneHash=phone_hash,
            saltDate=salt_resp.saltDate,
            specifiedDate=specified_date,
            lastVerifiedEpoch=last_verified_epoch,
        )
        trace["salt_request"] = {"method": "GET", "path": "/api/gateway/salt/today"}
        trace["salt_response"] = salt_resp.model_dump(mode="json")
    else:
        req_model = NumberRecyclingCheckRequest(
            phoneNumber=phone_number,
            specifiedDate=specified_date,
            lastVerifiedEpoch=last_verified_epoch,
        )

    req_json = req_model.model_dump(mode="json", exclude_none=True)
    gateway_resp = check_number_recycling(
        payload=req_model,
        client_tier="TIER_1_CONSUMER_APP",
        db=db,
    )
    resp_json = gateway_resp.model_dump(mode="json")

    trace["gateway_request"] = {
        "method": "POST",
        "path": "/api/gateway/v0.2/number-recycling/check",
        "headers": {
            "X-EpochGuard-Key": masked_key,
            "X-Client-Tier": "TIER_1_CONSUMER_APP",
        },
        "body": req_json,
    }
    trace["gateway_response"] = {
        "status_code": 200,
        "body": resp_json,
    }
    return resp_json, trace


@router.get("/config", response_model=QuickLifeConfigResponse)
def get_quicklife_config(db: Session = Depends(get_db)) -> QuickLifeConfigResponse:
    """Return current QuickLife protection_mode and privacy_mode."""
    cfg = _get_or_create_config(db)
    return QuickLifeConfigResponse(
        protection_mode=cfg.protection_mode,  # type: ignore[arg-type]
        privacy_mode=cfg.privacy_mode,  # type: ignore[arg-type]
    )


@router.post("/config", response_model=QuickLifeConfigResponse)
def update_quicklife_config(
    payload: QuickLifeConfigUpdateRequest,
    db: Session = Depends(get_db),
) -> QuickLifeConfigResponse:
    """Toggle QuickLife protection_mode (NAIVE_OTP / EPOCHGUARD_PROTECTED) and privacy_mode."""
    cfg = _get_or_create_config(db)
    if payload.protection_mode is not None:
        cfg.protection_mode = payload.protection_mode
    if payload.privacy_mode is not None:
        cfg.privacy_mode = payload.privacy_mode
    db.commit()
    db.refresh(cfg)
    return QuickLifeConfigResponse(
        protection_mode=cfg.protection_mode,  # type: ignore[arg-type]
        privacy_mode=cfg.privacy_mode,  # type: ignore[arg-type]
    )


@router.post("/auth/request-otp", response_model=RequestOtpResponse)
def request_otp(
    payload: RequestOtpRequest,
    db: Session = Depends(get_db),
) -> RequestOtpResponse:
    """Simulate SMS OTP dispatch and return predictable dev_otp ('123456') for UI popups."""
    try:
        normalized = normalize_e164(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    sim_now = get_sim_now(db)
    return RequestOtpResponse(
        phone_number=normalized,
        device_name=payload.device_name.strip(),
        dev_otp=DEMO_OTP_CODE,
        message=f"Simulated SMS OTP {DEMO_OTP_CODE} sent to {normalized}.",
        simulated_time=sim_now,
    )


@router.post("/auth/verify-otp", response_model=AuthOutcomeResponse)
def verify_otp(
    payload: VerifyOtpRequest,
    db: Session = Depends(get_db),
) -> AuthOutcomeResponse:
    """Verify OTP under NAIVE_OTP (vulnerable) or EPOCHGUARD_PROTECTED (epoch-verified) mode."""
    try:
        normalized = normalize_e164(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if payload.otp.strip() != DEMO_OTP_CODE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OTP code.",
        )

    cfg = _get_or_create_config(db)
    sim_now = get_sim_now(db)
    active_link = (
        db.query(PhoneIdentityLink)
        .filter(
            PhoneIdentityLink.phone_number == normalized,
            PhoneIdentityLink.is_active.is_(True),
        )
        .order_by(PhoneIdentityLink.id.desc())
        .first()
    )

    # -------------------------------------------------------------------------
    # NAIVE_OTP Mode: Ignores SIM recycling and ownership epochs (vulnerable!)
    # -------------------------------------------------------------------------
    if cfg.protection_mode == "NAIVE_OTP":
        if active_link is None:
            new_user, new_link, new_session = _provision_blank_user_with_link(
                db,
                phone_number=normalized,
                device_name=payload.device_name,
                sim_now=sim_now,
            )
            db.commit()
            return AuthOutcomeResponse(
                protection_mode=cfg.protection_mode,
                privacy_mode=cfg.privacy_mode,
                account_status="NEW_BLANK_PROFILE",
                security_breach_detected=False,
                new_account_provisioned=True,
                session_token=new_session.session_id,
                user=_serialize_user(new_user),
                linked_phone=_serialize_link(new_link),
                addresses=[],
                orders=[],
                network_trace=None,
                message="New QuickLife account provisioned via NAIVE_OTP.",
            )

        existing_user = db.query(AppUser).filter(AppUser.user_uuid == active_link.user_uuid).one()
        telecom_row = db.query(TelecomNumber).filter(TelecomNumber.e164_number == normalized).first()
        breach_detected = False
        if telecom_row is not None:
            breach_detected = (
                telecom_row.ownership_epoch != active_link.verified_epoch
                or _to_utc(telecom_row.epoch_started_at) > _to_utc(active_link.linked_at)
                or telecom_row.status == NumberStatus.DISCONNECTED_QUARANTINE
            )

        session_row = _create_session(db, existing_user.user_uuid, payload.device_name, sim_now)
        db.commit()
        addresses, orders = _load_user_assets(db, existing_user.user_uuid)

        return AuthOutcomeResponse(
            protection_mode=cfg.protection_mode,
            privacy_mode=cfg.privacy_mode,
            account_status=(
                "INHERITED_PREVIOUS_OWNER_BREACH" if breach_detected else "EXISTING_ACCOUNT_LOGIN"
            ),
            security_breach_detected=breach_detected,
            session_token=session_row.session_id,
            user=_serialize_user(existing_user),
            linked_phone=_serialize_link(active_link),
            addresses=addresses,
            orders=orders,
            network_trace=None,
            message=(
                "SECURITY BREACH: NAIVE_OTP granted full access to the previous SIM owner's profile, "
                "saved Bengaluru addresses, and order history!"
                if breach_detected
                else "Logged into existing QuickLife account via NAIVE_OTP."
            ),
        )

    # -------------------------------------------------------------------------
    # EPOCHGUARD_PROTECTED Mode: Verify ownership epoch via EpochGuard Gateway
    # -------------------------------------------------------------------------
    specified_dt = _to_utc(active_link.linked_at) if active_link is not None else sim_now
    verified_epoch = active_link.verified_epoch if active_link is not None else None

    gateway_resp, network_trace = _call_gateway_with_trace(
        db,
        phone_number=normalized,
        privacy_mode=cfg.privacy_mode,
        specified_date=specified_dt,
        last_verified_epoch=verified_epoch,
    )

    if active_link is None:
        new_user, new_link, new_session = _provision_blank_user_with_link(
            db,
            phone_number=normalized,
            device_name=payload.device_name,
            sim_now=sim_now,
        )
        db.commit()
        return AuthOutcomeResponse(
            protection_mode=cfg.protection_mode,
            privacy_mode=cfg.privacy_mode,
            account_status="NEW_BLANK_PROFILE",
            security_breach_detected=False,
            new_account_provisioned=True,
            session_token=new_session.session_id,
            user=_serialize_user(new_user),
            linked_phone=_serialize_link(new_link),
            addresses=[],
            orders=[],
            network_trace=network_trace,
            message="EpochGuard verified fresh number ownership; blank QuickLife profile provisioned.",
        )

    if gateway_resp["phoneNumberRecycled"] or gateway_resp["inEffectiveMnrl"]:
        old_user = _decouple_old_owner_and_notify(
            db,
            old_link=active_link,
            unlinked_reason="SIM_RECYCLED_EPOCH_MISMATCH",
            sim_now=sim_now,
        )
        new_user, new_link, new_session = _provision_blank_user_with_link(
            db,
            phone_number=normalized,
            device_name=payload.device_name,
            sim_now=sim_now,
        )
        db.commit()

        return AuthOutcomeResponse(
            protection_mode=cfg.protection_mode,
            privacy_mode=cfg.privacy_mode,
            account_status="DECOUPLED_AND_NEW_PROFILE_PROVISIONED",
            security_breach_detected=False,
            decoupled_previous_owner=True,
            new_account_provisioned=True,
            backup_email_alert_sent=True,
            session_token=new_session.session_id,
            user=_serialize_user(new_user),
            linked_phone=_serialize_link(new_link),
            addresses=[],
            orders=[],
            network_trace=network_trace,
            message=(
                f"EpochGuard blocked cross-owner inheritance: safely unlinked {normalized} from "
                f"previous owner ({old_user.backup_email}), revoked old sessions, sent backup email alert, "
                "and provisioned a fresh blank QuickLife account."
            ),
        )

    # Same owner verified — check Dormant Account + New Device step-up fallback
    if _is_dormant_new_device(
        db,
        user_uuid=active_link.user_uuid,
        device_name=payload.device_name,
        sim_now=sim_now,
    ):
        return AuthOutcomeResponse(
            protection_mode=cfg.protection_mode,
            privacy_mode=cfg.privacy_mode,
            account_status="STEP_UP_PIN_REQUIRED",
            security_breach_detected=False,
            step_up_required=True,
            challenge_type="DORMANT_ACCOUNT_NEW_DEVICE",
            network_trace=network_trace,
            message=(
                "Dormant account accessed from a new device. Enter your QuickLife Security PIN "
                "at POST /api/quicklife/auth/verify-pin to continue."
            ),
        )

    existing_user = db.query(AppUser).filter(AppUser.user_uuid == active_link.user_uuid).one()
    session_row = _create_session(db, existing_user.user_uuid, payload.device_name, sim_now)
    db.commit()
    addresses, orders = _load_user_assets(db, existing_user.user_uuid)

    return AuthOutcomeResponse(
        protection_mode=cfg.protection_mode,
        privacy_mode=cfg.privacy_mode,
        account_status="VERIFIED_SAME_OWNER_LOGIN",
        security_breach_detected=False,
        session_token=session_row.session_id,
        user=_serialize_user(existing_user),
        linked_phone=_serialize_link(active_link),
        addresses=addresses,
        orders=orders,
        network_trace=network_trace,
        message="EpochGuard confirmed continuous ownership epoch; login allowed.",
    )


@router.post("/auth/verify-pin", response_model=AuthOutcomeResponse)
def verify_step_up_pin(
    payload: VerifyPinRequest,
    db: Session = Depends(get_db),
) -> AuthOutcomeResponse:
    """Verify QuickLife Security PIN for Dormant Account + New Device step-up or backup recovery."""
    cfg = _get_or_create_config(db)
    sim_now = get_sim_now(db)

    user: AppUser | None = None
    active_link: PhoneIdentityLink | None = None

    if payload.backup_email:
        user = (
            db.query(AppUser)
            .filter(AppUser.backup_email == payload.backup_email.strip().lower())
            .first()
        )
    elif payload.phone_number:
        try:
            normalized = normalize_e164(payload.phone_number)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        latest_link = (
            db.query(PhoneIdentityLink)
            .filter(PhoneIdentityLink.phone_number == normalized)
            .order_by(PhoneIdentityLink.id.desc())
            .first()
        )
        if latest_link is not None:
            user = db.query(AppUser).filter(AppUser.user_uuid == latest_link.user_uuid).first()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either backup_email or phone_number alongside pin.",
        )

    if user is None or not verify_pin(payload.pin.strip(), user.security_pin_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid account identifier or Security PIN.",
        )

    active_link = (
        db.query(PhoneIdentityLink)
        .filter(
            PhoneIdentityLink.user_uuid == user.user_uuid,
            PhoneIdentityLink.is_active.is_(True),
        )
        .order_by(PhoneIdentityLink.id.desc())
        .first()
    )
    session_row = _create_session(db, user.user_uuid, payload.device_name, sim_now)
    db.commit()
    addresses, orders = _load_user_assets(db, user.user_uuid)

    return AuthOutcomeResponse(
        protection_mode=cfg.protection_mode,
        privacy_mode=cfg.privacy_mode,
        account_status="STEP_UP_PIN_VERIFIED",
        step_up_verified=True,
        session_token=session_row.session_id,
        user=_serialize_user(user),
        linked_phone=_serialize_link(active_link),
        addresses=addresses,
        orders=orders,
        message="Security PIN verified; account access granted.",
    )


@router.post("/auth/not-my-account", response_model=AuthOutcomeResponse)
def report_not_my_account(
    payload: NotMyAccountRequest | None = Body(default=None),
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
    db: Session = Depends(get_db),
) -> AuthOutcomeResponse:
    """One-tap emergency decoupling when a user lands inside someone else's inherited account."""
    cfg = _get_or_create_config(db)
    sim_now = get_sim_now(db)
    device_name = payload.device_name if payload else "Pixel 9 (QuickLife Android)"

    token = _extract_session_token(authorization, x_session_token)
    active_link: PhoneIdentityLink | None = None

    if token:
        session_row = _get_active_session_or_401(db, token)
        active_link = (
            db.query(PhoneIdentityLink)
            .filter(
                PhoneIdentityLink.user_uuid == session_row.user_uuid,
                PhoneIdentityLink.is_active.is_(True),
            )
            .order_by(PhoneIdentityLink.id.desc())
            .first()
        )
        device_name = session_row.device_name
    elif payload and payload.phone_number:
        try:
            normalized = normalize_e164(payload.phone_number)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        active_link = (
            db.query(PhoneIdentityLink)
            .filter(
                PhoneIdentityLink.phone_number == normalized,
                PhoneIdentityLink.is_active.is_(True),
            )
            .order_by(PhoneIdentityLink.id.desc())
            .first()
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide a session token header or phone_number to decouple.",
        )

    if active_link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active phone identity link found to decouple.",
        )

    phone_number = active_link.phone_number
    old_user = _decouple_old_owner_and_notify(
        db,
        old_link=active_link,
        unlinked_reason="USER_REPORTED_NOT_MY_ACCOUNT",
        sim_now=sim_now,
    )
    new_user, new_link, new_session = _provision_blank_user_with_link(
        db,
        phone_number=phone_number,
        device_name=device_name,
        sim_now=sim_now,
    )
    db.commit()

    return AuthOutcomeResponse(
        protection_mode=cfg.protection_mode,
        privacy_mode=cfg.privacy_mode,
        account_status="DECOUPLED_AND_NEW_PROFILE_PROVISIONED",
        security_breach_detected=False,
        decoupled_previous_owner=True,
        new_account_provisioned=True,
        backup_email_alert_sent=True,
        session_token=new_session.session_id,
        user=_serialize_user(new_user),
        linked_phone=_serialize_link(new_link),
        addresses=[],
        orders=[],
        message=(
            f"One-tap decoupling complete: {phone_number} was unlinked from {old_user.backup_email}, "
            "all prior sessions were revoked, and a blank QuickLife account was provisioned."
        ),
    )


@router.get("/me", response_model=QuickLifeMeResponse)
def get_quicklife_me(
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
    db: Session = Depends(get_db),
) -> QuickLifeMeResponse:
    """Return authenticated user's profile, addresses, orders, and linked phone metadata."""
    token = _extract_session_token(authorization, x_session_token)
    session_row = _get_active_session_or_401(db, token)
    user = db.query(AppUser).filter(AppUser.user_uuid == session_row.user_uuid).one()
    active_link = (
        db.query(PhoneIdentityLink)
        .filter(
            PhoneIdentityLink.user_uuid == user.user_uuid,
            PhoneIdentityLink.is_active.is_(True),
        )
        .order_by(PhoneIdentityLink.id.desc())
        .first()
    )
    addresses, orders = _load_user_assets(db, user.user_uuid)

    return QuickLifeMeResponse(
        session=QuickLifeSessionSchema(
            session_id=session_row.session_id,
            device_name=session_row.device_name,
            created_at=_to_utc(session_row.created_at),
            is_revoked=session_row.is_revoked,
        ),
        user=_serialize_user(user),
        linked_phone=_serialize_link(active_link),
        addresses=addresses,
        orders=orders,
    )


@router.get("/emails", response_model=EmailAlertsListResponse)
def list_backup_emails(db: Session = Depends(get_db)) -> EmailAlertsListResponse:
    """Return all backup email security alerts sent to decoupled users."""
    rows = db.query(EmailAlert).order_by(EmailAlert.created_at.desc(), EmailAlert.id.desc()).all()
    items = [
        EmailAlertSchema(
            id=row.id,
            recipient_email=row.recipient_email,
            subject=row.subject,
            body=row.body,
            created_at=_to_utc(row.created_at),
        )
        for row in rows
    ]
    return EmailAlertsListResponse(total=len(items), emails=items)
