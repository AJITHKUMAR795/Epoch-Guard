# EpochGuard MCP Server

Model Context Protocol (MCP) server built with Python `FastMCP` that exposes **EpochGuard's SIM Recycling & Effective MNRL Verification Gateway** as tools for AI customer-support, fraud-prevention, and trust-and-safety agents.

## Exposed Tools

| Tool | Arguments | Purpose |
| --- | --- | --- |
| `check_number_recycling` | `phone_number`, `last_verified_date`, `use_blind_hash=True`, `last_verified_epoch=None` | Verifies whether a SIM changed ownership epoch or entered quarantine before an agent resets passwords or discloses account details. |
| `get_effective_mnrl_status` | `phone_number` | Checks whether a number has an active revocation in Effective MNRL vs. a cleared same-owner reactivation. |
| `get_gateway_privacy_audit` | `limit=10` | Inspects zero-PII gateway telemetry (`phone_hash_prefix`, `client_tier`, `privacy_mode`). |

## Setup

```bash
cd mcp-server
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Start the EpochGuard FastAPI backend first (default `http://localhost:8000`), then run the MCP server over stdio:

```bash
python server.py
```

## Connect to Any MCP-Compatible AI Client

Add this entry to your MCP client configuration (Claude Desktop `claude_desktop_config.json`, Cursor `.cursor/mcp.json`, Antigravity, or VS Code MCP):

```json
{
  "mcpServers": {
    "epochguard": {
      "command": "C:/Users/ajith/OneDrive/Documents/EpochGuard/mcp-server/.venv/Scripts/python.exe",
      "args": [
        "C:/Users/ajith/OneDrive/Documents/EpochGuard/mcp-server/server.py"
      ],
      "env": {
        "EPOCHGUARD_BASE_URL": "http://localhost:8000",
        "EPOCHGUARD_API_KEY": "eg_demo_key_2026",
        "EPOCHGUARD_CLIENT_TIER": "TIER_1_CONSUMER_APP"
      }
    }
  }
}
```

> Replace the paths above with your local clone path (or `/path/to/mcp-server/.venv/bin/python` on macOS/Linux), or point `EPOCHGUARD_BASE_URL` at your deployed Vercel URL (`https://epoch-guard-psi.vercel.app`).
