"""Lightweight drop-in Python SDK for the EpochGuard Verification Gateway.

5-line quickstart:
    from epochguard_client import EpochGuardClient

    client = EpochGuardClient("http://localhost:8000", api_key="eg_demo_key_2026")
    decision = client.check_number_recycling("+919876543210", "2026-01-01T00:00:00Z")
    if decision.phone_number_recycled or decision.in_effective_mnrl:
        print(f"Action required: {decision.recommended_action}")
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import os
import re
from typing import Any, Literal

import httpx

_E164_PATTERN = re.compile(r"^\+[1-9]\d{6,14}$")

PrivacyMode = Literal["BLIND_SALTED_HASH", "STANDARD_E164"]
RecommendedAction = Literal["ALLOW", "DECOUPLE_AND_NEW_PROFILE", "STEP_UP_CHALLENGE"]


def normalize_e164(phone_number: str) -> str:
    """Normalize a phone string by stripping whitespace/punctuation and validating E.164."""
    cleaned = re.sub(r"[\s\-()]+", "", phone_number.strip())
    if not _E164_PATTERN.match(cleaned):
        raise ValueError(f"Invalid E.164 phone number: {phone_number!r}")
    return cleaned


def _format_iso_datetime(value: date | datetime | str) -> str:
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc).isoformat()
    stripped = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stripped):
        return f"{stripped}T00:00:00+00:00"
    return stripped


@dataclass(frozen=True)
class DailySalt:
    """Rotating carrier salt returned by GET /api/gateway/salt/today."""

    salt_date: str
    salt: str
    algorithm: str


@dataclass(frozen=True)
class RecyclingCheckDecision:
    """Typed verification decision returned by the EpochGuard Gateway."""

    phone_number_recycled: bool
    in_effective_mnrl: bool
    active_epoch_start: str
    privacy_mode: PrivacyMode
    recommended_action: RecommendedAction
    blind_hash_prefix: str | None = None

    @property
    def is_safe_to_allow(self) -> bool:
        """Return True only when the gateway recommends ALLOW."""
        return self.recommended_action == "ALLOW"


class EpochGuardClient:
    """Drop-in client for EpochGuard's privacy-preserving CAMARA Number Recycling Gateway."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        *,
        client_tier: str = "TIER_1_CONSUMER_APP",
        timeout: float = 10.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        resolved_url = (base_url or os.getenv("EPOCHGUARD_BASE_URL") or "http://localhost:8000").rstrip("/")
        resolved_key = api_key or os.getenv("EPOCHGUARD_API_KEY") or "eg_demo_key_2026"
        self.base_url = resolved_url
        self.api_key = resolved_key
        self.client_tier = client_tier
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(base_url=resolved_url, timeout=timeout)

    def close(self) -> None:
        """Close the underlying HTTPX client if owned by this instance."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "EpochGuardClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _headers(self) -> dict[str, str]:
        return {
            "X-EpochGuard-Key": self.api_key,
            "X-Client-Tier": self.client_tier,
        }

    def get_today_salt(self) -> DailySalt:
        """Fetch today's rotating salt and saltDate for local blind hashing."""
        response = self._client.get("/api/gateway/salt/today", headers=self._headers())
        response.raise_for_status()
        data = response.json()
        return DailySalt(
            salt_date=data["saltDate"],
            salt=data["salt"],
            algorithm=data["algorithm"],
        )

    @staticmethod
    def compute_blind_hash(phone_number: str, salt: str) -> str:
        """Compute SHA-256(normalized_e164 + ':' + daily_salt) locally without sending raw MSISDNs."""
        normalized = normalize_e164(phone_number)
        return hashlib.sha256(f"{normalized}:{salt}".encode("utf-8")).hexdigest()

    def check_number_recycling(
        self,
        phone_number: str,
        specified_date: date | datetime | str,
        *,
        last_verified_epoch: int | None = None,
        use_blind_hash: bool = True,
    ) -> RecyclingCheckDecision:
        """Verify whether a mobile number has changed ownership epoch or entered Effective MNRL."""
        normalized = normalize_e164(phone_number)
        specified_iso = _format_iso_datetime(specified_date)
        blind_prefix: str | None = None

        if use_blind_hash:
            daily_salt = self.get_today_salt()
            phone_hash = self.compute_blind_hash(normalized, daily_salt.salt)
            blind_prefix = phone_hash[:12]
            payload: dict[str, Any] = {
                "phoneHash": phone_hash,
                "saltDate": daily_salt.salt_date,
                "specifiedDate": specified_iso,
            }
        else:
            payload = {
                "phoneNumber": normalized,
                "specifiedDate": specified_iso,
            }

        if last_verified_epoch is not None:
            payload["lastVerifiedEpoch"] = last_verified_epoch

        response = self._client.post(
            "/api/gateway/v0.2/number-recycling/check",
            headers=self._headers(),
            json=payload,
        )
        response.raise_for_status()
        body = response.json()
        return RecyclingCheckDecision(
            phone_number_recycled=bool(body["phoneNumberRecycled"]),
            in_effective_mnrl=bool(body["inEffectiveMnrl"]),
            active_epoch_start=str(body["activeEpochStart"]),
            privacy_mode=body["privacyMode"],
            recommended_action=body["recommendedAction"],
            blind_hash_prefix=blind_prefix,
        )

    def get_effective_mnrl(self) -> dict[str, Any]:
        """Fetch live Effective MNRL revocations and cleared reactivations."""
        response = self._client.get("/api/carrier/mnrl/effective", headers=self._headers())
        response.raise_for_status()
        return dict(response.json())

    def get_audit_logs(self, limit: int = 10) -> dict[str, Any]:
        """Fetch recent zero-PII gateway audit logs."""
        response = self._client.get(
            "/api/gateway/audit-logs",
            params={"limit": limit},
            headers=self._headers(),
        )
        response.raise_for_status()
        return dict(response.json())
