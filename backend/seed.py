"""Database seed script for EpochGuard + QuickLife Indian demo data."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
import uuid

from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models import (
    ActiveSession,
    AppUser,
    DailySalt,
    EmailAlert,
    GatewayAuditLog,
    MnrlEvent,
    MnrlEventType,
    NumberStatus,
    PhoneIdentityLink,
    QuickLifeConfig,
    ServiceType,
    SimulatedClock,
    TelecomNumber,
    UserAddress,
    UserOrder,
    WebhookSubscriber,
)
from app.security import hash_pin


def reset_tables(db: Session) -> None:
    """Delete all rows in foreign-key safe order for a clean re-seed."""
    db.query(QuickLifeConfig).delete()
    db.query(WebhookSubscriber).delete()
    db.query(GatewayAuditLog).delete()
    db.query(EmailAlert).delete()
    db.query(ActiveSession).delete()
    db.query(UserOrder).delete()
    db.query(UserAddress).delete()
    db.query(PhoneIdentityLink).delete()
    db.query(AppUser).delete()
    db.query(MnrlEvent).delete()
    db.query(TelecomNumber).delete()
    db.query(DailySalt).delete()
    db.query(SimulatedClock).delete()
    db.commit()


def seed_database(db: Session, *, reset: bool = True) -> dict[str, int]:
    """Populate the database with realistic Indian telecom & QuickLife demo data."""
    if reset:
        reset_tables(db)
    elif db.query(SimulatedClock).first() is not None:
        return {
            "telecom_numbers": db.query(TelecomNumber).count(),
            "app_users": db.query(AppUser).count(),
        }

    sim_now = datetime.now(timezone.utc).replace(microsecond=0)

    # 1. Single-row simulated clock and initial daily carrier salt
    db.add(SimulatedClock(id=1, current_sim_time=sim_now))
    db.add(DailySalt(salt_date=sim_now.date(), salt_value=secrets.token_hex(32)))

    # 2. Telecom / Carrier side numbers (Arjun's + two additional active numbers)
    arjun_epoch_start = sim_now - timedelta(days=420)
    priya_epoch_start = sim_now - timedelta(days=260)
    rohan_disconnect = sim_now - timedelta(days=120)
    rohan_epoch_start = sim_now - timedelta(days=25)

    telecom_numbers = [
        TelecomNumber(
            e164_number="+919876543210",
            current_subscriber_name="Arjun Mehta",
            status=NumberStatus.ACTIVE,
            ownership_epoch=1,
            epoch_started_at=arjun_epoch_start,
            disconnected_at=None,
        ),
        TelecomNumber(
            e164_number="+919811122233",
            current_subscriber_name="Priya Nair",
            status=NumberStatus.ACTIVE,
            ownership_epoch=1,
            epoch_started_at=priya_epoch_start,
            disconnected_at=None,
        ),
        TelecomNumber(
            e164_number="+919822233344",
            current_subscriber_name="Rohan Kulkarni",
            status=NumberStatus.ACTIVE,
            ownership_epoch=2,
            epoch_started_at=rohan_epoch_start,
            disconnected_at=None,
        ),
    ]
    db.add_all(telecom_numbers)

    # Realistic historical carrier MNRL events for the carrier log viewer
    mnrl_events = [
        MnrlEvent(
            e164_number="+919876543210",
            event_type=MnrlEventType.REACTIVATED,
            timestamp=arjun_epoch_start,
            epoch_after=1,
        ),
        MnrlEvent(
            e164_number="+919811122233",
            event_type=MnrlEventType.REACTIVATED,
            timestamp=priya_epoch_start,
            epoch_after=1,
        ),
        MnrlEvent(
            e164_number="+919822233344",
            event_type=MnrlEventType.DISCONNECTED,
            timestamp=rohan_disconnect,
            epoch_after=1,
        ),
        MnrlEvent(
            e164_number="+919822233344",
            event_type=MnrlEventType.REASSIGNED,
            timestamp=rohan_epoch_start,
            epoch_after=2,
        ),
    ]
    db.add_all(mnrl_events)

    # 3. Consumer App ("QuickLife") decoupled identity for Arjun Mehta
    arjun_uuid = str(uuid.uuid4())
    arjun = AppUser(
        user_uuid=arjun_uuid,
        full_name="Arjun Mehta",
        backup_email="arjun.mehta@example.com",
        security_pin_hash=hash_pin("4829"),
        created_at=arjun_epoch_start + timedelta(days=2),
    )
    db.add(arjun)
    db.flush()

    db.add(
        PhoneIdentityLink(
            user_uuid=arjun_uuid,
            phone_number="+919876543210",
            linked_at=arjun_epoch_start + timedelta(days=2),
            verified_epoch=1,
            is_active=True,
            unlinked_reason=None,
        )
    )

    db.add_all(
        [
            UserAddress(
                user_uuid=arjun_uuid,
                label="Home",
                full_address="Flat 402, Palm Grove Residency, 12th Main, Indiranagar, Bengaluru 560038",
            ),
            UserAddress(
                user_uuid=arjun_uuid,
                label="Office",
                full_address="Tower B, 7th Floor, Ecospace Business Park, Bellandur, Bengaluru 560103",
            ),
        ]
    )

    db.add_all(
        [
            UserOrder(
                user_uuid=arjun_uuid,
                service_type=ServiceType.RIDE,
                summary="QuickRide Auto: Indiranagar 12th Main -> Bellandur Ecospace",
                amount_inr=Decimal("185.00"),
                created_at=sim_now - timedelta(days=6, hours=3),
            ),
            UserOrder(
                user_uuid=arjun_uuid,
                service_type=ServiceType.GROCERY,
                summary="QuickBasket: Nandini Milk, Filter Coffee, Idli Batter, Fresh Coriander",
                amount_inr=Decimal("462.50"),
                created_at=sim_now - timedelta(days=4, hours=7),
            ),
            UserOrder(
                user_uuid=arjun_uuid,
                service_type=ServiceType.RIDE,
                summary="QuickRide Cab: Indiranagar -> Kempegowda International Airport (T1)",
                amount_inr=Decimal("940.00"),
                created_at=sim_now - timedelta(days=2, hours=11),
            ),
            UserOrder(
                user_uuid=arjun_uuid,
                service_type=ServiceType.GROCERY,
                summary="QuickBasket: Alphonso Mangoes (1 kg), Basmati Rice, Cold Brew, Oats",
                amount_inr=Decimal("789.00"),
                created_at=sim_now - timedelta(hours=14),
            ),
        ]
    )

    db.add(
        ActiveSession(
            session_id=str(uuid.uuid4()),
            user_uuid=arjun_uuid,
            device_name="OnePlus 12 (QuickLife Android v4.18)",
            created_at=sim_now - timedelta(days=12),
            is_revoked=False,
        )
    )

    db.add(
        WebhookSubscriber(
            app_id="quicklife",
            endpoint="/api/quicklife/webhooks/sim-recycled",
            client_tier="TIER_1_CONSUMER_APP",
            is_active=True,
            created_at=sim_now,
        )
    )

    db.add(
        QuickLifeConfig(
            id=1,
            protection_mode="EPOCHGUARD_PROTECTED",
            privacy_mode="BLIND_SALTED_HASH",
        )
    )

    db.commit()

    return {
        "telecom_numbers": db.query(TelecomNumber).count(),
        "mnrl_events": db.query(MnrlEvent).count(),
        "daily_salts": db.query(DailySalt).count(),
        "app_users": db.query(AppUser).count(),
        "phone_identity_links": db.query(PhoneIdentityLink).count(),
        "user_addresses": db.query(UserAddress).count(),
        "user_orders": db.query(UserOrder).count(),
        "active_sessions": db.query(ActiveSession).count(),
    }


def main() -> None:
    """Initialize schema and seed demo data from the command line."""
    init_db()
    with SessionLocal() as db:
        counts = seed_database(db, reset=True)
    print("EpochGuard database initialized and seeded successfully:")
    for table_name, count in counts.items():
        print(f"  - {table_name}: {count}")


if __name__ == "__main__":
    main()
