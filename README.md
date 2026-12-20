# EpochGuard — Privacy-Preserving Recycled SIM & Ownership Epoch Verification Gateway

[![Live on Vercel](https://img.shields.io/badge/Live%20Demo-Vercel-000000?logo=vercel)](https://epoch-guard-psi.vercel.app)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLAlchemy-009688?logo=fastapi)](./backend/main.py)
[![React](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript%20%2B%20Tailwind-38BDF8?logo=react)](./frontend/src/App.tsx)
[![MCP](https://img.shields.io/badge/AI%20Agents-FastMCP%20Server-8B5CF6)](./mcp-server/server.py)

> **Stop recycled mobile numbers from silently handing a stranger someone else's digital life.**

---

## 1. The Problem: Recycled SIM Identity Inheritance in India

Across India, telecom operators must reclaim and reassign disconnected mobile numbers after a **90-day cooling-off quarantine** (per DoT/TRAI guidelines). Meanwhile, most consumer ride-hailing, quick-commerce, food-delivery, and messaging apps treat the mobile phone number (`+91...`) as the **primary user identity key** and rely solely on SMS OTP for login.

When a recycled SIM is issued to a new buyer:
1. The new buyer passes SMS OTP because they legitimately own the new SIM.
2. Consumer apps that have not unlinked the prior subscriber's phone mapping drop the new SIM buyer directly into the **previous owner's account** — exposing saved home/office addresses, ride histories, grocery orders, saved payment tokens, and impersonation risk.
3. Conversely, naive revocation lists without **same-owner reactivation reconciliation** cause false lockouts when a subscriber temporarily disconnects and later reactivates their own number.

---

## 2. How EpochGuard Solves It

EpochGuard introduces a **five-layer privacy-preserving defense** between Telecom Carriers and Consumer Applications:

1. **Monotonic Ownership Epochs (`ownership_epoch`)**:
   Every telecom number carries a monotonically incrementing `ownership_epoch` (Epoch `#1 → #2`) and `epoch_started_at` timestamp. Reassignment increments the epoch; same-owner reactivation does not.
2. **Effective MNRL Reconciliation (Zero False Lockouts)**:
   `Effective MNRL = Numbers with a DISCONNECTED event that do NOT have a newer REACTIVATED event for the same owner.`
   If the original subscriber pays their bill and reactivates during quarantine, the number is cleared from Effective MNRL and `ownership_epoch` remains unchanged.
3. **GSMA CAMARA Number Recycling `v0.2.0`-Aligned Gateway**:
   Consumer apps verify at login whether `ownership_epoch` changed, `epoch_started_at > linked_at`, or the number is currently quarantined in Effective MNRL, receiving actionable decisions: `ALLOW`, `STEP_UP_CHALLENGE`, or `DECOUPLE_AND_NEW_PROFILE`.
4. **Daily Rotating Salted Blind Hashing (Zero-PII Telemetry)**:
   Client apps fetch a rotating daily carrier salt (`GET /api/gateway/salt/today`) and compute `SHA-256(normalized_e164 + ":" + daily_salt)` locally. Neither the raw phone number nor the consumer app's name is ever stored in `gateway_audit_logs` (only a 12-character hash prefix and `client_tier`).
5. **Decoupled Immutable Identity (`user_uuid`) + MCP Agent Guardrails**:
   Apps store addresses, orders, and sessions under an immutable `user_uuid`, while `phone_identity_links` binds a phone number to a `verified_epoch`. When a SIM recycles, the old phone link is deactivated, old sessions are revoked, a backup email alert is dispatched, and the original owner retains 100% of their account via backup email + PIN recovery. AI support/fraud agents can also query EpochGuard via the included **MCP Server** (`/mcp-server`).

---

## 3. Architecture & Protocol Flow

### System Architecture

```mermaid
flowchart LR
    Carrier["Telecom Carrier & TRAI/DoT Simulator<br/>(telecom_numbers, mnrl_events, daily_salts)"]
    Reconcile["Effective MNRL & Epoch Engine<br/>(Disconnect / Reactivate / 90d Reassign)"]
    Gateway["EpochGuard Verification Gateway<br/>GSMA CAMARA v0.2.0 + Zero-PII Audit Log"]
    App["QuickLife Consumer App<br/>(Immutable user_uuid + phone_identity_links)"]
    Inbox["Original Owner Recovery<br/>(Backup Email Alert + Security PIN)"]
    SDK["Python & TypeScript SDKs<br/>(/sdk)"]
    MCP["FastMCP Server<br/>(/mcp-server for AI Agents)"]

    Carrier --> Reconcile
    Reconcile --> Gateway
    App -- "1. GET /salt/today" --> Gateway
    App -- "2. POST /check (phoneHash + specifiedDate)" --> Gateway
    Gateway -- "3. ALLOW / STEP_UP / DECOUPLE" --> App
    App -- "4. Unlink & Notify" --> Inbox
    SDK --> Gateway
    MCP --> Gateway
```

### Naive SMS OTP Breach vs. EpochGuard Protected Login

```mermaid
sequenceDiagram
    autonumber
    actor Arjun as Arjun Mehta (Epoch #1)
    actor Priya as Priya Nair (New SIM Buyer, Epoch #2)
    participant Carrier as Telecom Carrier (MNRL)
    participant App as QuickLife App
    participant EG as EpochGuard Gateway

    Arjun->>Carrier: Disconnects +919876543210
    Note over Carrier: 90-day quarantine elapses
    Priya->>Carrier: Buys recycled +919876543210 (Epoch #2)

    rect rgba(239, 68, 68, 0.12)
        Note over Priya,App: Vulnerable Mode: NAIVE_OTP
        Priya->>App: Login with +919876543210 + SMS OTP 123456
        App-->>Priya: SECURITY BREACH — Exposes Arjun's Bengaluru addresses & 4 orders!
    end

    rect rgba(16, 185, 129, 0.12)
        Note over Priya,EG: Protected Mode: EPOCHGUARD_PROTECTED (Blind Salted Hash)
        Priya->>App: Login with +919876543210 + SMS OTP 123456
        App->>EG: GET /api/gateway/salt/today
        EG-->>App: { saltDate, salt }
        Note over App: Local SHA-256("+919876543210:" + salt)
        App->>EG: POST /v0.2/number-recycling/check { phoneHash, lastVerifiedEpoch: 1 }
        EG-->>App: { phoneNumberRecycled: true, recommendedAction: "DECOUPLE_AND_NEW_PROFILE" }
        App->>App: Unlink Arjun's phone, revoke old sessions, preserve Arjun's user_uuid
        App-->>Arjun: Backup Email Alert (arjun.mehta@example.com)
        App-->>Priya: Clean blank QuickLife profile (0 leaked addresses, 0 orders)
    end
```

---

## 4. Quick Start

### Option A: One-Command Docker Launch

```bash
cp .env.example .env
docker compose up --build
```

- **EpochGuard Live Lab UI:** http://localhost:5173
- **FastAPI Backend & Swagger:** http://localhost:8000/docs

### Option B: Local Development (Backend + Frontend)

**1. Backend (FastAPI + SQLite)**

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python seed.py
uvicorn main:app --reload --port 8000
```

**2. Frontend (React + Vite + Tailwind)**

```bash
cd frontend
cp .env.example .env
pnpm install
pnpm run dev
```

Open **http://localhost:5173**.

**3. Run Automated Security Verification Suite (21 Tests)**

```bash
cd backend
pytest -v
```

### Option C: Drop-In SDKs & MCP Server

- **Python SDK (`/sdk/python/epochguard_client.py`)**
  ```python
  from epochguard_client import EpochGuardClient

  client = EpochGuardClient("http://localhost:8000", api_key="eg_demo_key_2026")
  decision = client.check_number_recycling("+919876543210", "2026-01-01T00:00:00Z")
  if decision.phone_number_recycled or decision.in_effective_mnrl:
      print(f"Decouple: {decision.recommended_action}")
  ```
- **TypeScript SDK (`/sdk/typescript/epochguardClient.ts`)**: Zero-dependency `fetch` + `crypto.subtle` client for Node.js 18+ and Next.js.
- **MCP Server (`/mcp-server/server.py`)**: See [mcp-server/README.md](./mcp-server/README.md) to connect `check_number_recycling`, `get_effective_mnrl_status`, and `get_gateway_privacy_audit` to any MCP-compatible AI agent.

---

## 5. API Reference

| Service | Method & Path | Purpose |
| --- | --- | --- |
| **System** | `GET /health` | Health check, DB backend, simulated clock, entity counts |
| **Carrier** | `GET /api/carrier/numbers` | List SIM numbers, active subscriber, status, epoch, quarantine age |
| **Carrier** | `POST /api/carrier/numbers/{e164}/disconnect` | Move `ACTIVE` SIM into `DISCONNECTED_QUARANTINE` + log MNRL |
| **Carrier** | `POST /api/carrier/numbers/{e164}/reactivate` | Reactivate quarantined SIM for same owner (preserves epoch) |
| **Carrier** | `POST /api/carrier/numbers/{e164}/reassign` | Reassign after 90-day quarantine (increments epoch + webhook push) |
| **Carrier** | `POST /api/carrier/clock/advance` | Fast-forward simulated clock (`+30` / `+90` days) |
| **Carrier** | `GET /api/carrier/mnrl/effective` | Live Effective MNRL vs. cleared reactivations + raw events |
| **Carrier** | `POST /api/carrier/reset-demo` | Wipe and re-seed Day 0 Indian demo dataset |
| **Gateway** | `POST /api/gateway/v0.2/number-recycling/check` | GSMA CAMARA v0.2.0 check (`BLIND_SALTED_HASH` or `STANDARD_E164`) |
| **Gateway** | `GET /api/gateway/salt/today` | Fetch today's rotating public carrier salt (`saltDate`, `salt`) |
| **Gateway** | `GET /api/gateway/audit-logs` | Zero-PII gateway telemetry (`12-char` hash prefix, `client_tier`) |
| **Gateway** | `POST /api/gateway/webhooks/register` | Subscribe consumer app endpoints to hashed revocation notices |
| **QuickLife** | `GET / POST /api/quicklife/config` | Toggle `NAIVE_OTP` vs. `EPOCHGUARD_PROTECTED` & privacy hashing mode |
| **QuickLife** | `POST /api/quicklife/auth/request-otp` | Simulate SMS OTP (`dev_otp: "123456"`) |
| **QuickLife** | `POST /api/quicklife/auth/verify-otp` | Execute login under active protection & privacy mode |
| **QuickLife** | `POST /api/quicklife/auth/verify-pin` | Dormant-account step-up & backup-email PIN recovery (`4829`) |
| **QuickLife** | `POST /api/quicklife/auth/not-my-account` | One-tap emergency decoupling of an inherited account |
| **QuickLife** | `GET /api/quicklife/me` & `GET /api/quicklife/emails` | Fetch authenticated user profile & backup email security inbox |

---

## 6. 60-Second Interactive Demo Walkthrough

1. **0:00 – 0:12 | See the Breach (`Vulnerable: Naive SMS OTP`)**:
   - In the Top Control Bar, switch Global Protection to **`Vulnerable: Naive SMS OTP`**.
   - Click Guided Demo Steps **(1) → (2) → (3) → (4)** (or manually Disconnect SIM → `+90 Days` → Reassign to `Priya Nair` → Login with `123456`).
   - Observe the vivid red **`IDENTITY LEAK DETECTED`** banner on the QuickLife phone mockup exposing **Arjun Mehta's** Bengaluru Indiranagar/Bellandur addresses and 4 recent ride/grocery orders.
2. **0:12 – 0:20 | Reset & Enable EpochGuard**:
   - Click **`Reset Demo`** and toggle Global Protection to **`Protected: EpochGuard Gateway`** (`Blind Salted SHA-256`).
3. **0:20 – 0:40 | Watch EpochGuard Block Inheritance**:
   - Click Guided Steps **(1) → (2) → (3) → (4)**.
   - Observe Priya receive a **green `EPOCHGUARD PROTECTED — CLEAN ACCOUNT CREATED`** screen with **0 leaked addresses** and **0 leaked orders**.
4. **0:40 – 0:52 | Inspect Zero-PII Wire Telemetry**:
   - In the **`Live API & Privacy Inspector`** tab below, show side-by-side that QuickLife held `+919876543210` + `QuickLife App` locally, while the telecom gateway received only `phoneHash: <12c>...` + `specifiedDate` and logged zero raw numbers or app names.
5. **0:52 – 1:00 | Prove Original Owner Data Continuity**:
   - Open the **`Original Owner's Backup Email Inbox`** tab (`1 NEW` badge), read Arjun's automated alert, and click **`Recover Account via Backup Email & PIN`** (`4829`) to restore Arjun's preserved Bengaluru addresses and 4 orders cleanly.

---

## Deployment

- **Unified Full-Stack (Vercel Services Beta):** Configured via [vercel.json](./vercel.json) (live at https://epoch-guard-psi.vercel.app).
- **Standalone Backend (Render):** Configured via [render.yaml](./render.yaml) (`uvicorn main:app --host 0.0.0.0 --port $PORT`).
