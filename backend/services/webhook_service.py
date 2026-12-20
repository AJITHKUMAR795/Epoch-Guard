"""Consumer app webhook registry and hashed revocation push dispatcher."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models import WebhookSubscriber
from services.privacy_service import compute_blind_phone_hash

WebhookHandler = Callable[[Session, dict[str, Any]], dict[str, Any] | None]

# In-process handler callbacks keyed by app_id (for local demo app listeners).
_IN_PROCESS_HANDLERS: dict[str, WebhookHandler] = {}


def register_consumer_webhook_handler(app_id: str, handler: WebhookHandler) -> None:
    """Attach an in-process callback handler for a registered subscriber app_id."""
    _IN_PROCESS_HANDLERS[app_id] = handler


def upsert_webhook_subscriber(
    db: Session,
    *,
    app_id: str,
    endpoint: str,
    client_tier: str = "TIER_1_CONSUMER_APP",
    created_at: datetime,
) -> WebhookSubscriber:
    """Create or update a persisted webhook subscriber for hashed revocation notices."""
    cleaned_id = app_id.strip().lower()
    existing = db.query(WebhookSubscriber).filter(WebhookSubscriber.app_id == cleaned_id).first()
    if existing is None:
        existing = WebhookSubscriber(
            app_id=cleaned_id,
            endpoint=endpoint.strip(),
            client_tier=client_tier.strip(),
            is_active=True,
            created_at=created_at,
        )
        db.add(existing)
    else:
        existing.endpoint = endpoint.strip()
        existing.client_tier = client_tier.strip()
        existing.is_active = True

    db.commit()
    db.refresh(existing)
    return existing


def dispatch_reassignment_webhooks(
    db: Session,
    *,
    e164_number: str,
    new_epoch: int,
    epoch_started_at: datetime,
    sim_now: datetime,
) -> list[dict[str, Any]]:
    """Push a privacy-preserving hashed revocation notice to all active subscribed apps."""
    salt_date = sim_now.date()
    blind_hash = compute_blind_phone_hash(e164_number, salt_date, db)

    hashed_notice: dict[str, Any] = {
        "event_type": "SIM_REASSIGNED_REVOCATION",
        "blind_phone_hash": blind_hash,
        "phone_hash_prefix": blind_hash[:12],
        "salt_date": salt_date.isoformat(),
        "new_ownership_epoch": new_epoch,
        "epoch_started_at": epoch_started_at.isoformat(),
        "timestamp": sim_now.isoformat(),
    }

    subscribers = (
        db.query(WebhookSubscriber)
        .filter(WebhookSubscriber.is_active.is_(True))
        .order_by(WebhookSubscriber.id.asc())
        .all()
    )

    deliveries: list[dict[str, Any]] = []
    for sub in subscribers:
        handler = _IN_PROCESS_HANDLERS.get(sub.app_id)
        if handler is not None:
            result = handler(db, hashed_notice)
            deliveries.append(
                {
                    "app_id": sub.app_id,
                    "endpoint": sub.endpoint,
                    "status": "DELIVERED",
                    "detail": result or hashed_notice,
                }
            )
        else:
            deliveries.append(
                {
                    "app_id": sub.app_id,
                    "endpoint": sub.endpoint,
                    "status": "DISPATCHED_HASHED_NOTICE",
                    "detail": hashed_notice,
                }
            )
    return deliveries
