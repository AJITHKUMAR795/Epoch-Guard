/**
 * Lightweight drop-in TypeScript SDK for the EpochGuard Verification Gateway.
 * Works in Node.js 18+, Next.js App Router/API routes, Edge runtimes, Bun, and Deno.
 *
 * 5-line quickstart:
 *   const client = new EpochGuardClient({ baseUrl: 'http://localhost:8000', apiKey: 'eg_demo_key_2026' });
 *   const decision = await client.checkNumberRecycling('+919876543210', '2026-01-01T00:00:00Z');
 *   if (decision.phoneNumberRecycled || decision.inEffectiveMnrl) {
 *     console.warn(`Action required: ${decision.recommendedAction}`);
 *   }
 */

export type PrivacyMode = 'BLIND_SALTED_HASH' | 'STANDARD_E164';
export type RecommendedAction = 'ALLOW' | 'DECOUPLE_AND_NEW_PROFILE' | 'STEP_UP_CHALLENGE';

export interface EpochGuardClientConfig {
  baseUrl?: string;
  apiKey?: string;
  clientTier?: string;
  fetchImpl?: typeof fetch;
}

export interface DailySaltResponse {
  saltDate: string;
  salt: string;
  algorithm: string;
}

export interface CheckNumberRecyclingOptions {
  lastVerifiedEpoch?: number;
  useBlindHash?: boolean;
}

export interface RecyclingCheckDecision {
  phoneNumberRecycled: boolean;
  inEffectiveMnrl: boolean;
  activeEpochStart: string;
  privacyMode: PrivacyMode;
  recommendedAction: RecommendedAction;
  blindHashPrefix?: string;
}

const E164_REGEX = /^\+[1-9]\d{6,14}$/;

export function normalizeE164(phoneNumber: string): string {
  const cleaned = phoneNumber.trim().replace(/[\s\-()]+/g, '');
  if (!E164_REGEX.test(cleaned)) {
    throw new Error(`Invalid E.164 phone number: ${phoneNumber}`);
  }
  return cleaned;
}

function normalizeIsoDate(value: Date | string): string {
  if (value instanceof Date) {
    return value.toISOString();
  }
  const trimmed = value.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    return `${trimmed}T00:00:00Z`;
  }
  return trimmed;
}

async function sha256Hex(input: string): Promise<string> {
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) {
    throw new Error('Web Crypto subtle API is unavailable in this runtime.');
  }
  const encoded = new TextEncoder().encode(input);
  const digest = await subtle.digest('SHA-256', encoded);
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, '0'))
    .join('');
}

export class EpochGuardClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;
  private readonly clientTier: string;
  private readonly fetchImpl: typeof fetch;

  constructor(config: EpochGuardClientConfig = {}) {
    this.baseUrl = (config.baseUrl ?? 'http://localhost:8000').replace(/\/+$/, '');
    this.apiKey = config.apiKey ?? 'eg_demo_key_2026';
    this.clientTier = config.clientTier ?? 'TIER_1_CONSUMER_APP';
    this.fetchImpl = config.fetchImpl ?? globalThis.fetch.bind(globalThis);
  }

  private headers(): Record<string, string> {
    return {
      'Content-Type': 'application/json',
      'X-EpochGuard-Key': this.apiKey,
      'X-Client-Tier': this.clientTier,
    };
  }

  async getTodaySalt(): Promise<DailySaltResponse> {
    const res = await this.fetchImpl(`${this.baseUrl}/api/gateway/salt/today`, {
      method: 'GET',
      headers: this.headers(),
    });
    if (!res.ok) {
      throw new Error(`EpochGuard salt request failed (${res.status}): ${await res.text()}`);
    }
    return (await res.json()) as DailySaltResponse;
  }

  async computeBlindHash(phoneNumber: string, salt: string): Promise<string> {
    const normalized = normalizeE164(phoneNumber);
    return sha256Hex(`${normalized}:${salt}`);
  }

  async checkNumberRecycling(
    phoneNumber: string,
    specifiedDate: Date | string,
    options: CheckNumberRecyclingOptions = {}
  ): Promise<RecyclingCheckDecision> {
    const normalized = normalizeE164(phoneNumber);
    const specifiedIso = normalizeIsoDate(specifiedDate);
    const useBlindHash = options.useBlindHash ?? true;

    let payload: Record<string, unknown>;
    let blindHashPrefix: string | undefined;

    if (useBlindHash) {
      const saltInfo = await this.getTodaySalt();
      const phoneHash = await this.computeBlindHash(normalized, saltInfo.salt);
      blindHashPrefix = phoneHash.slice(0, 12);
      payload = {
        phoneHash,
        saltDate: saltInfo.saltDate,
        specifiedDate: specifiedIso,
      };
    } else {
      payload = {
        phoneNumber: normalized,
        specifiedDate: specifiedIso,
      };
    }

    if (options.lastVerifiedEpoch !== undefined) {
      payload.lastVerifiedEpoch = options.lastVerifiedEpoch;
    }

    const res = await this.fetchImpl(`${this.baseUrl}/api/gateway/v0.2/number-recycling/check`, {
      method: 'POST',
      headers: this.headers(),
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(`EpochGuard check failed (${res.status}): ${await res.text()}`);
    }

    const decision = (await res.json()) as RecyclingCheckDecision;
    return {
      ...decision,
      blindHashPrefix,
    };
  }

  async getAuditLogs(limit = 10): Promise<Record<string, unknown>> {
    const res = await this.fetchImpl(`${this.baseUrl}/api/gateway/audit-logs?limit=${limit}`, {
      method: 'GET',
      headers: this.headers(),
    });
    if (!res.ok) {
      throw new Error(`EpochGuard audit-logs request failed (${res.status}): ${await res.text()}`);
    }
    return (await res.json()) as Record<string, unknown>;
  }
}
