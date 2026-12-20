# EpochGuard Drop-In SDKs

Lightweight client libraries for integrating **EpochGuard** (GSMA CAMARA Number Recycling v0.2.0 + Privacy-Preserving Blind Salted Hashing) into consumer apps, fintech backends, and auth pipelines.

## Python SDK (`/sdk/python/epochguard_client.py`)

Requires `httpx>=0.28.1` (`pip install httpx`).

```python
from epochguard_client import EpochGuardClient

client = EpochGuardClient("http://localhost:8000", api_key="eg_demo_key_2026")
decision = client.check_number_recycling("+919876543210", "2026-01-01T00:00:00Z")
if decision.phone_number_recycled or decision.in_effective_mnrl:
    print(f"Decouple old profile: {decision.recommended_action}")
```

## TypeScript SDK (`/sdk/typescript/epochguardClient.ts`)

Zero external dependencies — uses standard `fetch` and Web Crypto `crypto.subtle` (Node.js 18+, Next.js, Edge runtimes, Bun, Deno).

```ts
import { EpochGuardClient } from './epochguardClient';

const client = new EpochGuardClient({ baseUrl: 'http://localhost:8000', apiKey: 'eg_demo_key_2026' });
const decision = await client.checkNumberRecycling('+919876543210', '2026-01-01T00:00:00Z');
if (decision.phoneNumberRecycled || decision.inEffectiveMnrl) {
  console.warn(`Decouple old profile: ${decision.recommendedAction}`);
}
```
