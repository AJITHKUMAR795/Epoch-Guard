"""FastAPI entry point for EpochGuard Gateway & QuickLife Demo Backend."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, get_db, init_db
from app.models import AppUser, SimulatedClock, TelecomNumber
from app.schemas import HealthResponse
from routers.carrier import router as carrier_router
from routers.gateway import router as gateway_router
from routers.quicklife import router as quicklife_router
from seed import seed_database

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure database tables exist and seed initial demo data if empty."""
    init_db()
    with SessionLocal() as db:
        seed_database(db, reset=False)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Privacy-Preserving Recycled SIM & Ownership Epoch Verification Gateway "
        "with decoupled consumer identity (QuickLife demo)."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(carrier_router)
app.include_router(gateway_router)
app.include_router(quicklife_router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify API availability, database connectivity, and simulated clock state."""
    db.execute(text("SELECT 1"))
    clock = db.query(SimulatedClock).first()
    telecom_count = db.query(TelecomNumber).count()
    users_count = db.query(AppUser).count()

    backend_name = "sqlite" if settings.database_url.startswith("sqlite") else "postgresql"

    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        database_connected=True,
        database_backend=backend_name,
        simulated_time=clock.current_sim_time if clock else None,
        telecom_numbers_count=telecom_count,
        app_users_count=users_count,
    )
