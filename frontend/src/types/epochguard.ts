export type NumberStatus = 'ACTIVE' | 'DISCONNECTED_QUARANTINE' | 'REASSIGNED';
export type MnrlEventType = 'DISCONNECTED' | 'REACTIVATED' | 'REASSIGNED';
export type ServiceType = 'RIDE' | 'GROCERY';
export type ProtectionMode = 'NAIVE_OTP' | 'EPOCHGUARD_PROTECTED';
export type PrivacyMode = 'BLIND_SALTED_HASH' | 'STANDARD_E164';

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  database_connected: boolean;
  database_backend: string;
  simulated_time: string | null;
  telecom_numbers_count: number;
  app_users_count: number;
}

export interface CarrierNumber {
  id: number;
  e164_number: string;
  current_subscriber_name: string | null;
  status: NumberStatus;
  ownership_epoch: number;
  epoch_started_at: string;
  disconnected_at: string | null;
  days_in_quarantine: number;
  simulated_current_time: string;
}

export interface CarrierNumbersListResponse {
  simulated_current_time: string;
  total: number;
  numbers: CarrierNumber[];
}

export interface WebhookDelivery {
  app_id: string;
  endpoint: string;
  status: string;
  detail: Record<string, unknown>;
}

export interface ReassignNumberResponse {
  number: CarrierNumber;
  quarantine_bypassed: boolean;
  warning: string | null;
  triggered_webhooks: WebhookDelivery[];
}

export interface ClockAdvanceResponse {
  previous_sim_time: string;
  current_sim_time: string;
  advanced_days: number;
}

export interface EffectiveMnrlEntry {
  e164_number: string;
  disconnected_at: string;
  disconnected_epoch: number;
  current_status: NumberStatus;
  current_epoch: number;
}

export interface ClearedReactivation {
  e164_number: string;
  disconnected_at: string;
  reactivated_at: string;
  preserved_epoch: number;
}

export interface MnrlEvent {
  id: number;
  e164_number: string;
  event_type: MnrlEventType;
  timestamp: string;
  epoch_after: number;
}

export interface EffectiveMnrlResponse {
  simulated_current_time: string;
  effective_mnrl_count: number;
  effective_mnrl: EffectiveMnrlEntry[];
  cleared_reactivations_count: number;
  cleared_reactivations: ClearedReactivation[];
  raw_events: MnrlEvent[];
}

export interface ResetDemoResponse {
  status: string;
  message: string;
  simulated_current_time: string;
  seeded_counts: Record<string, number>;
}

export interface QuickLifeConfig {
  protection_mode: ProtectionMode;
  privacy_mode: PrivacyMode;
}

export interface RequestOtpResponse {
  phone_number: string;
  device_name: string;
  dev_otp: string;
  message: string;
  simulated_time: string;
}

export interface QuickLifeUser {
  user_uuid: string;
  full_name: string;
  backup_email: string;
  created_at: string;
}

export interface QuickLifeAddress {
  id: number;
  label: string;
  full_address: string;
}

export interface QuickLifeOrder {
  id: number;
  service_type: ServiceType;
  summary: string;
  amount_inr: string | number;
  created_at: string;
}

export interface QuickLifePhoneLink {
  id: number;
  phone_number: string;
  linked_at: string;
  verified_epoch: number;
  is_active: boolean;
  unlinked_reason: string | null;
}

export interface AuthOutcomeResponse {
  protection_mode: ProtectionMode;
  privacy_mode: PrivacyMode;
  account_status: string;
  security_breach_detected: boolean;
  decoupled_previous_owner: boolean;
  new_account_provisioned: boolean;
  backup_email_alert_sent: boolean;
  step_up_required: boolean;
  challenge_type: string | null;
  step_up_verified: boolean;
  session_token: string | null;
  user: QuickLifeUser | null;
  linked_phone: QuickLifePhoneLink | null;
  addresses: QuickLifeAddress[];
  orders: QuickLifeOrder[];
  network_trace: Record<string, unknown> | null;
  message: string;
}

export interface EmailAlert {
  id: number;
  recipient_email: string;
  subject: string;
  body: string;
  created_at: string;
}

export interface EmailAlertsListResponse {
  total: number;
  emails: EmailAlert[];
}

export interface GatewayAuditLogItem {
  id: number;
  timestamp: string;
  phone_hash_prefix: string;
  client_tier: string;
  specified_date: string;
  recycled_result: boolean;
  privacy_mode: string;
}

export interface GatewayAuditLogsResponse {
  total: number;
  logs: GatewayAuditLogItem[];
}

export interface NetworkTraceRecord {
  id: string;
  capturedAt: string;
  phoneNumber: string;
  privacyMode: PrivacyMode;
  protectionMode: ProtectionMode;
  accountStatus: string;
  trace: Record<string, unknown> | null;
}
