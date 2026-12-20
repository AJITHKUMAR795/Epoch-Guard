import { useState } from 'react';
import {
  ArrowRight,
  ChevronDown,
  ChevronUp,
  Database,
  Eye,
  EyeOff,
  Inbox,
  KeyRound,
  Lock,
  Mail,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import type {
  EmailAlert,
  GatewayAuditLogItem,
  NetworkTraceRecord,
  PrivacyMode,
} from '../types/epochguard';
import { JsonSyntaxBlock } from './JsonSyntaxBlock';

export type ObservabilityTab = 'inspector' | 'inbox';

interface ObservabilityDockProps {
  activeTab: ObservabilityTab;
  isExpanded: boolean;
  privacyMode: PrivacyMode;
  traceHistory: NetworkTraceRecord[];
  auditLogs: GatewayAuditLogItem[];
  emails: EmailAlert[];
  unreadEmailCount: number;
  busyAction: string | null;
  onSelectTab: (tab: ObservabilityTab) => void;
  onToggleExpand: () => void;
  onRefreshTelemetry: () => void;
  onRecoverArjunAccount: (backupEmail: string, pin: string) => void;
}

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
    timeZone: 'UTC',
  });
}

export function ObservabilityDock({
  activeTab,
  isExpanded,
  privacyMode,
  traceHistory,
  auditLogs,
  emails,
  unreadEmailCount,
  busyAction,
  onSelectTab,
  onToggleExpand,
  onRefreshTelemetry,
  onRecoverArjunAccount,
}: ObservabilityDockProps) {
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [selectedEmailId, setSelectedEmailId] = useState<number | null>(null);
  const [recoveryPin, setRecoveryPin] = useState('4829');

  const activeTrace =
    traceHistory.find((t) => t.id === selectedTraceId) || traceHistory[0] || null;
  const activeEmail = emails.find((e) => e.id === selectedEmailId) || emails[0] || null;

  const gatewayReqBody =
    (activeTrace?.trace?.gateway_request as { body?: Record<string, unknown> } | undefined)?.body ??
    null;
  const wirePhoneHash =
    typeof gatewayReqBody?.phoneHash === 'string'
      ? `${gatewayReqBody.phoneHash.slice(0, 12)}...`
      : null;
  const wirePhoneNumber =
    typeof gatewayReqBody?.phoneNumber === 'string' ? gatewayReqBody.phoneNumber : null;
  const wireSpecifiedDate =
    typeof gatewayReqBody?.specifiedDate === 'string'
      ? gatewayReqBody.specifiedDate.slice(0, 10)
      : null;

  return (
    <section className="mt-6 rounded-2xl border border-slate-800/90 bg-slate-900/65 shadow-xl">
      {/* Drawer Tab Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onSelectTab('inspector')}
            className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === 'inspector'
                ? 'border-cyan-500/50 bg-cyan-500/15 text-cyan-200 shadow-glowCyan'
                : 'border-slate-800 bg-slate-950/70 text-slate-400 hover:text-slate-200'
            }`}
          >
            <Terminal className="h-4 w-4 text-cyan-400" />
            <span>Live API &amp; Privacy Inspector</span>
            <span className="rounded-md bg-slate-800/90 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
              {auditLogs.length} logs
            </span>
          </button>

          <button
            type="button"
            onClick={() => onSelectTab('inbox')}
            className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === 'inbox'
                ? 'border-emerald-500/50 bg-emerald-500/15 text-emerald-200 shadow-glowEmerald'
                : 'border-slate-800 bg-slate-950/70 text-slate-400 hover:text-slate-200'
            }`}
          >
            <Inbox className="h-4 w-4 text-emerald-400" />
            <span>Original Owner&apos;s Backup Email Inbox</span>
            {unreadEmailCount > 0 ? (
              <span className="inline-flex animate-pulse items-center rounded-full bg-rose-500 px-2 py-0.5 font-mono text-[10px] font-bold text-white">
                {unreadEmailCount} NEW
              </span>
            ) : (
              <span className="rounded-md bg-slate-800/90 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                {emails.length}
              </span>
            )}
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={onRefreshTelemetry}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:text-white disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <button
            type="button"
            onClick={onToggleExpand}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:text-white"
          >
            {isExpanded ? (
              <>
                <ChevronDown className="h-3.5 w-3.5" />
                Collapse
              </>
            ) : (
              <>
                <ChevronUp className="h-3.5 w-3.5" />
                Expand
              </>
            )}
          </button>
        </div>
      </div>

      {/* Collapsible Content */}
      {isExpanded && (
        <div className="p-4 sm:p-5">
          {activeTab === 'inspector' ? (
            <div className="space-y-5">
              {/* Side-by-Side Privacy Boundary Highlight */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-11 lg:items-stretch">
                <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4 lg:col-span-5">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-200">
                      <Eye className="h-4 w-4 text-amber-400" />
                      What QuickLife Had Locally
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-medium text-slate-300">
                      Consumer App Memory
                    </span>
                  </div>
                  <div className="mt-3 space-y-2 text-xs">
                    <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2">
                      <span className="text-slate-400">Raw Phone Number</span>
                      <span className="font-mono font-semibold text-amber-200">
                        {activeTrace?.phoneNumber ?? '+919876543210'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2">
                      <span className="text-slate-400">Consumer App Identity</span>
                      <span className="font-semibold text-white">QuickLife App</span>
                    </div>
                  </div>
                </div>

                <div className="hidden items-center justify-center lg:col-span-1 lg:flex">
                  <div className="flex h-10 w-10 items-center justify-center rounded-full border border-cyan-500/40 bg-cyan-500/10 text-cyan-300">
                    <ArrowRight className="h-5 w-5" />
                  </div>
                </div>

                <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/20 p-4 lg:col-span-5">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-cyan-200">
                      {privacyMode === 'BLIND_SALTED_HASH' ? (
                        <EyeOff className="h-4 w-4 text-cyan-400" />
                      ) : (
                        <Lock className="h-4 w-4 text-amber-400" />
                      )}
                      What Crossed the Wire to Telecom/Gateway
                    </span>
                    <span className="rounded bg-cyan-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-cyan-300">
                      {activeTrace?.privacyMode ?? privacyMode}
                    </span>
                  </div>
                  <div className="mt-3 space-y-2 text-xs">
                    {activeTrace?.protectionMode === 'NAIVE_OTP' ? (
                      <div className="flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2.5 text-red-200">
                        <ShieldAlert className="h-4 w-4 shrink-0 text-red-400" />
                        <span>
                          No Gateway call made — Naive SMS OTP bypassed verification completely.
                        </span>
                      </div>
                    ) : (
                      <>
                        <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2">
                          <span className="text-slate-400">
                            {wirePhoneNumber ? 'Standard E.164' : 'Blinded Identifier'}
                          </span>
                          <span className="font-mono font-semibold text-cyan-200">
                            {wirePhoneHash
                              ? `phoneHash: ${wirePhoneHash}`
                              : wirePhoneNumber
                                ? `phoneNumber: ${wirePhoneNumber}`
                                : 'phoneHash: <pending login>'}
                          </span>
                        </div>
                        <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2">
                          <span className="text-slate-400">Epoch / Date &amp; App Exposure</span>
                          <span className="font-mono text-[11px] text-emerald-300">
                            specifiedDate: {wireSpecifiedDate ?? 'YYYY-MM-DD'} • ZERO app name
                          </span>
                        </div>
                      </>
                    )}
                  </div>
                </div>
              </div>

              {/* Request/Response JSON Trace + Zero-PII Audit Log Table */}
              <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
                {/* Raw Request & Response JSON Inspector */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                      Real-Time Gateway Wire Packet (JSON)
                    </h3>
                    {traceHistory.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {traceHistory.slice(0, 4).map((item, idx) => (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => setSelectedTraceId(item.id)}
                            className={`rounded-md border px-2 py-0.5 font-mono text-[10px] transition ${
                              activeTrace?.id === item.id
                                ? 'border-cyan-500/60 bg-cyan-500/20 text-cyan-200'
                                : 'border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-200'
                            }`}
                          >
                            #{traceHistory.length - idx} • {item.privacyMode === 'BLIND_SALTED_HASH' ? 'Blind' : 'E.164'}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  {activeTrace?.trace ? (
                    <div className="space-y-3">
                      {Boolean(activeTrace.trace.salt_response) && (
                        <div>
                          <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                            1. Rotating Daily Salt Handshake (GET /api/gateway/salt/today)
                          </div>
                          <JsonSyntaxBlock
                            data={activeTrace.trace.salt_response}
                            maxHeightClass="max-h-28"
                          />
                        </div>
                      )}
                      <div>
                        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                          2. Verification Request (POST /api/gateway/v0.2/number-recycling/check)
                        </div>
                        <JsonSyntaxBlock
                          data={activeTrace.trace.gateway_request}
                          maxHeightClass="max-h-44"
                        />
                      </div>
                      <div>
                        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-400">
                          3. Gateway Decision Response (200 OK)
                        </div>
                        <JsonSyntaxBlock
                          data={activeTrace.trace.gateway_response}
                          maxHeightClass="max-h-44"
                        />
                      </div>
                    </div>
                  ) : (
                    <div className="flex min-h-[220px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-950/60 p-6 text-center text-xs text-slate-400">
                      <Terminal className="mb-2 h-6 w-6 text-slate-600" />
                      <p className="font-medium text-slate-300">No Gateway wire packet captured yet.</p>
                      <p className="mt-1 max-w-sm text-[11px] text-slate-500">
                        Sign into QuickLife in <span className="text-emerald-300">EpochGuard Protected</span>{' '}
                        mode (or run Guided Demo Step 4) to inspect the live salted-hash JSON packet.
                      </p>
                    </div>
                  )}
                </div>

                {/* Live Zero-PII Audit Log Table */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Database className="h-4 w-4 text-emerald-400" />
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                        Telecom Zero-PII Audit Logs (/api/gateway/audit-logs)
                      </h3>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                      <ShieldCheck className="h-3 w-3" />
                      0 Raw MSISDNs • 0 App Names
                    </span>
                  </div>

                  <div className="max-h-[380px] overflow-auto rounded-xl border border-slate-800 bg-slate-950">
                    <table className="w-full border-collapse text-left text-[11px]">
                      <thead className="sticky top-0 bg-slate-900 text-[10px] uppercase tracking-wider text-slate-400">
                        <tr>
                          <th className="px-3 py-2">Hash Prefix (12c)</th>
                          <th className="px-3 py-2">Client Tier</th>
                          <th className="px-3 py-2">Specified Date</th>
                          <th className="px-3 py-2">Recycled</th>
                          <th className="px-3 py-2">Mode</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80">
                        {auditLogs.length > 0 ? (
                          auditLogs.map((row) => (
                            <tr key={row.id} className="hover:bg-slate-900/60">
                              <td className="px-3 py-2 font-mono font-semibold text-cyan-300">
                                {row.phone_hash_prefix}…
                              </td>
                              <td className="px-3 py-2 font-mono text-slate-300">{row.client_tier}</td>
                              <td className="px-3 py-2 font-mono text-slate-400">
                                {row.specified_date}
                              </td>
                              <td className="px-3 py-2">
                                <span
                                  className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                                    row.recycled_result
                                      ? 'bg-rose-500/20 text-rose-300'
                                      : 'bg-emerald-500/15 text-emerald-300'
                                  }`}
                                >
                                  {String(row.recycled_result)}
                                </span>
                              </td>
                              <td className="px-3 py-2 font-mono text-[10px] text-slate-400">
                                {row.privacy_mode}
                              </td>
                            </tr>
                          ))
                        ) : (
                          <tr>
                            <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                              No gateway lookups logged yet. Trigger a protected QuickLife login to
                              populate zero-PII carrier telemetry.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>
          ) : (
            /* Original Owner's Backup Email Inbox */
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
              {/* Message List */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3 lg:col-span-4">
                <div className="flex items-center justify-between px-1 pb-1 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  <span>Inbox: arjun.mehta@example.com</span>
                  <span className="font-mono">{emails.length}</span>
                </div>

                {emails.length > 0 ? (
                  emails.map((email) => (
                    <button
                      key={email.id}
                      type="button"
                      onClick={() => setSelectedEmailId(email.id)}
                      className={`w-full rounded-xl border p-3 text-left transition ${
                        activeEmail?.id === email.id
                          ? 'border-emerald-500/50 bg-emerald-500/10'
                          : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                          <Mail className="h-3.5 w-3.5" />
                          QuickLife Trust &amp; Safety
                        </span>
                        <span className="font-mono text-[10px] text-slate-500">
                          {formatDateTime(email.created_at).slice(0, 11)}
                        </span>
                      </div>
                      <div className="mt-1 truncate text-xs font-bold text-white">
                        {email.subject}
                      </div>
                      <div className="mt-0.5 truncate text-[11px] text-slate-400">
                        To: {email.recipient_email}
                      </div>
                    </button>
                  ))
                ) : (
                  <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
                    No security alerts sent yet. Run a protected login after SIM reassignment to
                    trigger Arjun&apos;s automated safety alert.
                  </div>
                )}
              </div>

              {/* Email Reader + Account Recovery Simulation */}
              <div className="flex flex-col justify-between gap-4 rounded-xl border border-slate-800 bg-slate-950/80 p-5 lg:col-span-8">
                {activeEmail ? (
                  <>
                    <div>
                      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
                        <div>
                          <h3 className="text-sm font-bold text-white">{activeEmail.subject}</h3>
                          <div className="mt-1 text-xs text-slate-400">
                            From: <span className="text-slate-200">security@quicklife.example</span>{' '}
                            • To:{' '}
                            <span className="font-mono text-cyan-300">
                              {activeEmail.recipient_email}
                            </span>
                          </div>
                        </div>
                        <span className="rounded-md bg-slate-900 px-2.5 py-1 font-mono text-[10px] text-slate-400">
                          {formatDateTime(activeEmail.created_at)} UTC
                        </span>
                      </div>

                      <div className="mt-4 whitespace-pre-line rounded-xl border border-slate-800/80 bg-slate-900/50 p-4 text-xs leading-relaxed text-slate-200">
                        {activeEmail.body}
                      </div>
                    </div>

                    {/* Working Recovery Simulation */}
                    <div className="flex flex-col gap-3 rounded-xl border border-cyan-500/30 bg-cyan-950/25 p-4 sm:flex-row sm:items-center sm:justify-between">
                      <div>
                        <div className="flex items-center gap-1.5 text-xs font-bold text-cyan-200">
                          <KeyRound className="h-4 w-4 text-cyan-400" />
                          Prove Data Continuity: Recover Arjun&apos;s Account
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-300">
                          Verify <span className="font-mono">{activeEmail.recipient_email}</span>{' '}
                          with Security PIN (default <span className="font-mono">4829</span>) to
                          confirm Arjun&apos;s Bengaluru addresses &amp; 4 orders remain intact.
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <input
                          type="password"
                          value={recoveryPin}
                          onChange={(e) => setRecoveryPin(e.target.value)}
                          aria-label="Recovery Security PIN"
                          className="w-20 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-center font-mono text-xs text-white focus:border-cyan-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={Boolean(busyAction) || !recoveryPin.trim()}
                          onClick={() =>
                            onRecoverArjunAccount(activeEmail.recipient_email, recoveryPin.trim())
                          }
                          className="inline-flex items-center gap-1.5 rounded-xl bg-cyan-500 px-3.5 py-2 text-xs font-bold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
                        >
                          <ShieldCheck className="h-4 w-4" />
                          Recover Account via Backup Email &amp; PIN
                        </button>
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="flex min-h-[220px] flex-col items-center justify-center text-center text-xs text-slate-500">
                    <Mail className="mb-2 h-6 w-6 text-slate-600" />
                    <p className="font-medium text-slate-300">Backup inbox is currently empty.</p>
                    <p className="mt-1 max-w-md text-[11px] text-slate-500">
                      When EpochGuard decouples +919876543210 from Arjun Mehta, an automated
                      security email appears here with 1-click PIN recovery.
                    </p>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
