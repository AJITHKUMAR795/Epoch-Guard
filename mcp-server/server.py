"""EpochGuard Model Context Protocol (MCP) Server using FastMCP."""

from __future__ import annotations

import hashlib
import os
import re
from typing import Any

import httpx
try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # pragma: no cover - compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP  # type: ignore[import-not-found]

_E164_PATTERN = re.compile(r"^\+[1-9]\d{6,14}$")

EPOCHGUARD_BASE_URL = os.getenv("EPOCHGUARD_BASE_URL", "http://localhost:8000").rstrip("/")
EPOCHGUARD_API_KEY = os.getenv("EPOCHGUARD_API_KEY", "eg_demo_key_2026")
EPOCHGUARD_CLIENT_TIER = os.getenv("EPOCHGUARD_CLIENT_TIER", "TIER_1_CONSUMER_APP")

mcp = FastMCP("EpochGuard Gateway")


def _normalize_e164(phone_number: str) -> str:
    cleaned = re.sub(r"[\s\-()]+", "", phone_number.strip())
    if not _E164_PATTERN.match(cleaned):
        raise ValueError(f"Invalid E.164 phone number: {phone_number!r}")
    return cleaned


def _normalize_iso_datetime(value: str) -> str:
    stripped = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stripped):
        return f"{stripped}T00:00:00+00:00"
    return stripped


def _gateway_headers() -> dict[str, str]:
    return {
        "X-EpochGuard-Key": EPOCHGUARD_API_KEY,
        "X-Client-Tier": EPOCHGUARD_CLIENT_TIER,
    }


@mcp.tool()
def check_number_recycling(
    phone_number: str,
    last_verified_date: str,
    use_blind_hash: bool = True,
    last_verified_epoch: int | None = None,
) -> dict[str, Any]:
    """
    Verify whether a customer's mobile number was recycled or disconnected since `last_verified_date`.

    AI customer-support or fraud-prevention agents should call this BEFORE initiating password resets,
    OTP recovery, or disclosing account details to a caller/chat user.
    """
    normalized = _normalize_e164(phone_number)
    specified_iso = _normalize_iso_datetime(last_verified_date)

    with httpx.Client(base_url=EPOCHGUARD_BASE_URL, timeout=10.0) as client:
        blind_hash_prefix: str | None = None
        if use_blind_hash:
            salt_res = client.get("/api/gateway/salt/today", headers=_gateway_headers())
            salt_res.raise_for_status()
            salt_data = salt_res.json()
            phone_hash = hashlib.sha256(
                f"{normalized}:{salt_data['salt']}".encode("utf-8")
            ).hexdigest()
            blind_hash_prefix = phone_hash[:12]
            payload: dict[str, Any] = {
                "phoneHash": phone_hash,
                "saltDate": salt_data["saltDate"],
                "specifiedDate": specified_iso,
            }
        else:
            payload = {
                "phoneNumber": normalized,
                "specifiedDate": specified_iso,
            }

        if last_verified_epoch is not None:
            payload["lastVerifiedEpoch"] = last_verified_epoch

        check_res = client.post(
            "/api/gateway/v0.2/number-recycling/check",
            headers=_gateway_headers(),
            json=payload,
        )
        check_res.raise_for_status()
        result = check_res.json()

    recommended = result["recommendedAction"]
    return {
        **result,
        "safe_to_proceed": recommended == "ALLOW",
        "blind_hash_prefix": blind_hash_prefix,
        "agent_guidance": (
            "Ownership epoch verified continuous; safe to assist account holder."
            if recommended == "ALLOW"
            else (
                "SIM ownership recycled; DO NOT share prior owner details or reset account—decouple phone link."
                if recommended == "DECOUPLE_AND_NEW_PROFILE"
                else "Number is currently disconnected/quarantined in Effective MNRL; require step-up PIN/email verification."
            )
        ),
    }


@mcp.tool()
def get_effective_mnrl_status(phone_number: str) -> dict[str, Any]:
    """
    Check whether a mobile number is currently in the carrier's Effective MNRL
    (disconnected without a subsequent same-owner reactivation).
    """
    normalized = _normalize_e164(phone_number)
    with httpx.Client(base_url=EPOCHGUARD_BASE_URL, timeout=10.0) as client:
        res = client.get("/api/carrier/mnrl/effective", headers=_gateway_headers())
        res.raise_for_status()
        data = res.json()

    active_match = next(
        (item for item in data.get("effective_mnrl", []) if item["e164_number"] == normalized),
        None,
    )
    cleared_match = next(
        (
            item
            for item in data.get("cleared_reactivations", [])
            if item["e164_number"] == normalized
        ),
        None,
    )
    return {
        "phone_number": normalized,
        "in_effective_mnrl": active_match is not None,
        "active_revocation": active_match,
        "cleared_reactivation": cleared_match,
        "simulated_current_time": data.get("simulated_current_time"),
    }


@mcp.tool()
def get_gateway_privacy_audit(limit: int = 10) -> dict[str, Any]:
    """
    Inspect recent zero-PII verification gateway audit logs (12-char blind hash prefixes only;
    never contains raw phone numbers or consumer app names).
    """
    bounded_limit = max(1, min(limit, 200))
    with httpx.Client(base_url=EPOCHGUARD_BASE_URL, timeout=10.0) as client:
        res = client.get(
            "/api/gateway/audit-logs",
            params={"limit": bounded_limit},
            headers=_gateway_headers(),
        )
        res.raise_for_status()
        return dict(res.json())


if __name__ == "__main__":
    mcp.run()
