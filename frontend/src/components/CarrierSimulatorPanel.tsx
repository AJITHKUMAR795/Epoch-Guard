import { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  History,
  PowerOff,
  Radio,
  RefreshCw,
  ShieldCheck,
  UserCheck,
  UserPlus,
} from 'lucide-react';
import type { CarrierNumber, EffectiveMnrlResponse, NumberStatus } from '../types/epochguard';

interface CarrierSimulatorPanelProps {
  numbers: CarrierNumber[];
  selectedE164: string;
  mnrl: EffectiveMnrlResponse | null;
  busyAction: string | null;
  carrierWarning: string | null;
  onSelectNumber: (e164: string) => void;
  onDisconnect: (e164: string) => void;
  onReactivate: (e164: string, subscriberName?: string) => void;
  onReassign: (e164: string, newSubscriber: string, forceBypass90d: boolean) => void;
}

function formatIndianPhone(e164: string): string {
  if (e164.startsWith('+91') && e164.length === 13) {
    return `+91 ${e164.slice(3, 8)} ${e164.slice(8)}`;
  }
  return e164;
}

function formatDate(iso: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

function StatusBadge({ status }: { status: NumberStatus }) {
  if (status === 'ACTIVE') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
        ACTIVE
      </span>
    );
  }
  if (status === 'DISCONNECTED_QUARANTINE') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-xs font-semibold text-amber-300">
        <Clock className="h-3 w-3" />
        QUARANTINE
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/40 bg-cyan-500/15 px-2.5 py-0.5 text-xs font-semibold text-cyan-300">
      REASSIGNED
    </span>
  );
}

export function CarrierSimulatorPanel({
  numbers,
  selectedE164,
  mnrl,
  busyAction,
  carrierWarning,
  onSelectNumber,
  onDisconnect,
  onReactivate,
  onReassign,
}: CarrierSimulatorPanelProps) {
  const [newSubscriberName, setNewSubscriberName] = useState('Priya Nair');
  const [forceBypass90d, setForceBypass90d] = useState(false);

  const selected = numbers.find((n) => n.e164_number === selectedE164) || numbers[0] || null;
  const isQuarantined = selected?.status === 'DISCONNECTED_QUARANTINE';
  const isActive = selected?.status === 'ACTIVE';
  const quarantineDays = selected?.days_in_quarantine ?? 0;
  const quarantineReady = quarantineDays >= 90;
  const quarantineProgress = Math.min(100, Math.round((quarantineDays / 90) * 100));

  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-slate-800/90 bg-slate-900/60 p-5 shadow-xl">
      {/* Panel Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
            <Radio className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
              Telecom Carrier &amp; TRAI/DoT Simulator
            </h2>
            <p className="text-xs text-slate-400">
              Authoritative Ownership Epoch Registry &amp; MNRL Feed
            </p>
          </div>
        </div>

        {/* MSISDN Selector Pills */}
        <div className="flex flex-wrap gap-1.5">
          {numbers.map((num) => (
            <button
              key={num.e164_number}
              type="button"
              onClick={() => onSelectNumber(num.e164_number)}
              className={`rounded-lg border px-2.5 py-1 font-mono text-xs transition ${
                selected?.e164_number === num.e164_number
                  ? 'border-cyan-500/60 bg-cyan-500/15 text-cyan-200'
                  : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-700 hover:text-slate-200'
              }`}
            >
              {formatIndianPhone(num.e164_number)}
            </button>
          ))}
        </div>
      </div>

      {/* Active SIM Card Visual */}
      {selected ? (
        <div className="relative overflow-hidden rounded-2xl border border-slate-700/80 bg-gradient-to-br from-slate-900 via-slate-900 to-slate-950 p-5 shadow-inner">
          <div className="pointer-events-none absolute -right-10 -top-10 h-40 w-40 rounded-full bg-cyan-500/10 blur-2xl" />

          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-3.5">
              {/* Metallic SIM Chip Graphic */}
              <div className="flex h-12 w-14 shrink-0 items-center justify-center rounded-xl border border-amber-400/40 bg-gradient-to-br from-amber-300/20 via-amber-500/10 to-amber-700/20 text-amber-300">
                <Cpu className="h-6 w-6" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-xl font-bold tracking-tight text-white">
                    {formatIndianPhone(selected.e164_number)}
                  </span>
                  <StatusBadge status={selected.status} />
                </div>
                <div className="mt-1 flex items-center gap-2 text-sm text-slate-300">
                  <span className="text-slate-400">Subscriber:</span>
                  <span className="font-semibold text-white">
                    {selected.current_subscriber_name || 'Unassigned'}
                  </span>
                </div>
              </div>
            </div>

            {/* Ownership Epoch Counter */}
            <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/40 px-3.5 py-2 text-right">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                Ownership Epoch
              </div>
              <div className="font-mono text-2xl font-bold text-cyan-200">
                Epoch #{selected.ownership_epoch}
              </div>
              <div className="text-[11px] text-slate-400">
                Started {formatDate(selected.epoch_started_at)}
              </div>
            </div>
          </div>

          {/* Quarantine Progress Bar */}
          {isQuarantined && (
            <div className="mt-4 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-amber-200">
                  TRAI/DoT 90-Day Cooling-Off Quarantine
                </span>
                <span className="font-mono text-amber-300">
                  {quarantineDays} / 90 days {quarantineReady ? '(Eligible for Reassignment)' : ''}
                </span>
              </div>
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-950">
                <div
                  className={`h-full rounded-full transition-all duration-300 ${
                    quarantineReady ? 'bg-emerald-400' : 'bg-amber-400'
                  }`}
                  style={{ width: `${quarantineProgress}%` }}
                />
              </div>
            </div>
          )}

          {/* Carrier Warning Banner */}
          {carrierWarning && (
            <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <span>{carrierWarning}</span>
            </div>
          )}

          {/* Carrier Lifecycle Action Buttons */}
          <div className="mt-5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <button
              type="button"
              disabled={!isActive || Boolean(busyAction)}
              onClick={() => onDisconnect(selected.e164_number)}
              className="flex items-center justify-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/15 px-3.5 py-2.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <PowerOff className="h-4 w-4" />
              Disconnect SIM (Quarantine)
            </button>

            <button
              type="button"
              disabled={!isQuarantined || Boolean(busyAction)}
              onClick={() =>
                onReactivate(selected.e164_number, selected.current_subscriber_name || undefined)
              }
              className="flex items-center justify-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2.5 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/25 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <RefreshCw className="h-4 w-4" />
              Reactivate for Original Owner
            </button>
          </div>

          {/* Reassign to New Buyer Box */}
          <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
              <div className="flex-1">
                <label
                  htmlFor="new-buyer-input"
                  className="mb-1 block text-[11px] font-medium text-slate-400"
                >
                  New SIM Buyer Name
                </label>
                <input
                  id="new-buyer-input"
                  type="text"
                  value={newSubscriberName}
                  onChange={(e) => setNewSubscriberName(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white focus:border-cyan-500 focus:outline-none"
                  placeholder="Priya Nair"
                />
              </div>

              <div className="flex flex-col gap-1.5 sm:items-end">
                <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-400">
                  <input
                    type="checkbox"
                    checked={forceBypass90d}
                    onChange={(e) => setForceBypass90d(e.target.checked)}
                    className="rounded border-slate-700 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
                  />
                  <span>Force bypass 90d rule</span>
                </label>
                <button
                  type="button"
                  disabled={!isQuarantined || !newSubscriberName.trim() || Boolean(busyAction)}
                  onClick={() =>
                    onReassign(selected.e164_number, newSubscriberName.trim(), forceBypass90d)
                  }
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-cyan-500/50 bg-cyan-500/20 px-4 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/30 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <UserPlus className="h-4 w-4" />
                  Reassign to New Buyer (&quot;{newSubscriberName || 'Priya Nair'}&quot;)
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-6 text-center text-xs text-slate-400">
          Loading carrier SIM directory...
        </div>
      )}

      {/* Live Effective MNRL Mini-Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-cyan-400" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
              Live Effective MNRL Reconciliation
            </h3>
          </div>
          <div className="flex items-center gap-2 text-[11px]">
            <span className="rounded-md bg-amber-500/15 px-2 py-0.5 font-mono text-amber-300">
              Active Revocations: {mnrl?.effective_mnrl_count ?? 0}
            </span>
            <span className="rounded-md bg-emerald-500/15 px-2 py-0.5 font-mono text-emerald-300">
              Reactivations Cleared: {mnrl?.cleared_reactivations_count ?? 0}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {/* Active Effective MNRL */}
          <div className="rounded-lg border border-slate-800/90 bg-slate-900/60 p-2.5">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-amber-300">
              Effective MNRL (Un-reactivated Revocations)
            </div>
            {mnrl && mnrl.effective_mnrl.length > 0 ? (
              <div className="space-y-1.5">
                {mnrl.effective_mnrl.map((item) => (
                  <div
                    key={`${item.e164_number}-${item.disconnected_epoch}`}
                    className="flex items-center justify-between rounded-md border border-slate-800 bg-slate-950/80 px-2.5 py-1.5 text-xs"
                  >
                    <div>
                      <div className="font-mono font-semibold text-slate-100">
                        {formatIndianPhone(item.e164_number)}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        Revoked Epoch #{item.disconnected_epoch} • {formatDate(item.disconnected_at)}
                      </div>
                    </div>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                      {item.current_status === 'DISCONNECTED_QUARANTINE'
                        ? 'QUARANTINED'
                        : `EPOCH #${item.current_epoch}`}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="py-3 text-center text-xs text-slate-500">
                No active revocations in Effective MNRL.
              </div>
            )}
          </div>

          {/* Reactivations Cleared */}
          <div className="rounded-lg border border-slate-800/90 bg-slate-900/60 p-2.5">
            <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              Same-Owner Reactivations Cleared
            </div>
            {mnrl && mnrl.cleared_reactivations.length > 0 ? (
              <div className="space-y-1.5">
                {mnrl.cleared_reactivations.map((item, idx) => (
                  <div
                    key={`${item.e164_number}-${idx}`}
                    className="flex items-center justify-between rounded-md border border-emerald-500/20 bg-emerald-500/5 px-2.5 py-1.5 text-xs"
                  >
                    <div>
                      <div className="font-mono font-semibold text-emerald-200">
                        {formatIndianPhone(item.e164_number)}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        Reactivated {formatDate(item.reactivated_at)}
                      </div>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">
                      <CheckCircle2 className="h-3 w-3" />
                      Epoch #{item.preserved_epoch} Kept
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center gap-1 py-3 text-center text-xs text-slate-500">
                <UserCheck className="h-4 w-4 text-slate-600" />
                <span>Disconnect &amp; Reactivate a SIM to verify zero false lockout.</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
