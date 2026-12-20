import type {
  AuthOutcomeResponse,
  CarrierNumber,
  CarrierNumbersListResponse,
  ClockAdvanceResponse,
  EffectiveMnrlResponse,
  EmailAlertsListResponse,
  GatewayAuditLogsResponse,
  HealthResponse,
  PrivacyMode,
  ProtectionMode,
  QuickLifeConfig,
  ReassignNumberResponse,
  RequestOtpResponse,
  ResetDemoResponse,
} from '../types/epochguard';

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL !== undefined
    ? (import.meta.env.VITE_API_BASE_URL as string)
    : import.meta.env.DEV
      ? 'http://localhost:8000'
      : '';
const EPOCHGUARD_API_KEY =
  (import.meta.env.VITE_EPOCHGUARD_API_KEY as string | undefined) || 'eg_demo_key_2026';

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  headers.set('X-EpochGuard-Key', EPOCHGUARD_API_KEY);

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody.detail) {
        detail = errBody.detail;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export const api = {
  baseUrl: API_BASE_URL,

  getHealth: () => request<HealthResponse>('/health'),

  // Carrier Simulator (/api/carrier)
  getCarrierNumbers: () => request<CarrierNumbersListResponse>('/api/carrier/numbers'),

  disconnectNumber: (e164: string) =>
    request<CarrierNumber>(`/api/carrier/numbers/${encodeURIComponent(e164)}/disconnect`, {
      method: 'POST',
    }),

  reactivateNumber: (e164: string, subscriberName?: string) =>
    request<CarrierNumber>(`/api/carrier/numbers/${encodeURIComponent(e164)}/reactivate`, {
      method: 'POST',
      body: subscriberName ? JSON.stringify({ subscriber_name: subscriberName }) : undefined,
    }),

  reassignNumber: (e164: string, newSubscriberName: string, forceBypass90d = false) =>
    request<ReassignNumberResponse>(`/api/carrier/numbers/${encodeURIComponent(e164)}/reassign`, {
      method: 'POST',
      body: JSON.stringify({
        new_subscriber_name: newSubscriberName,
        force_bypass_90d: forceBypass90d,
      }),
    }),

  advanceClock: (days: number) =>
    request<ClockAdvanceResponse>('/api/carrier/clock/advance', {
      method: 'POST',
      body: JSON.stringify({ days }),
    }),

  getEffectiveMnrl: () => request<EffectiveMnrlResponse>('/api/carrier/mnrl/effective'),

  resetDemo: () =>
    request<ResetDemoResponse>('/api/carrier/reset-demo', {
      method: 'POST',
    }),

  // QuickLife Consumer App (/api/quicklife)
  getQuickLifeConfig: () => request<QuickLifeConfig>('/api/quicklife/config'),

  updateQuickLifeConfig: (payload: Partial<{ protection_mode: ProtectionMode; privacy_mode: PrivacyMode }>) =>
    request<QuickLifeConfig>('/api/quicklife/config', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  requestOtp: (phoneNumber: string, deviceName: string) =>
    request<RequestOtpResponse>('/api/quicklife/auth/request-otp', {
      method: 'POST',
      body: JSON.stringify({ phone_number: phoneNumber, device_name: deviceName }),
    }),

  verifyOtp: (phoneNumber: string, otp: string, deviceName: string) =>
    request<AuthOutcomeResponse>('/api/quicklife/auth/verify-otp', {
      method: 'POST',
      body: JSON.stringify({ phone_number: phoneNumber, otp, device_name: deviceName }),
    }),

  verifyPin: (payload: {
    phone_number?: string;
    backup_email?: string;
    pin: string;
    device_name: string;
  }) =>
    request<AuthOutcomeResponse>('/api/quicklife/auth/verify-pin', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  reportNotMyAccount: (sessionToken: string | null, phoneNumber?: string, deviceName?: string) =>
    request<AuthOutcomeResponse>('/api/quicklife/auth/not-my-account', {
      method: 'POST',
      headers: sessionToken ? { 'X-Session-Token': sessionToken } : undefined,
      body: JSON.stringify({
        phone_number: phoneNumber,
        device_name: deviceName || 'Pixel 9 (Priya)',
      }),
    }),

  getBackupEmails: () => request<EmailAlertsListResponse>('/api/quicklife/emails'),

  getGatewayAuditLogs: (limit = 50) =>
    request<GatewayAuditLogsResponse>(`/api/gateway/audit-logs?limit=${limit}`),
};
