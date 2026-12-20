import {
  Activity,
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  EyeOff,
  FastForward,
  Lock,
  Play,
  RotateCcw,
  Shield,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import type { PrivacyMode, ProtectionMode } from '../types/epochguard';

interface TopControlBarProps {
  backendOnline: boolean;
  simTime: string | null;
  protectionMode: ProtectionMode;
  privacyMode: PrivacyMode;
  guidedStep: number;
  busyAction: string | null;
  onToggleProtection: (mode: ProtectionMode) => void;
  onTogglePrivacy: (mode: PrivacyMode) => void;
  onAdvanceDays: (days: number) => void;
  onResetDemo: () => void;
  onRunGuidedStep: (step: number) => void;
}

const GUIDED_STEPS = [
  { id: 1, title: 'Arjun uses QuickLife', subtitle: 'Epoch #1 active owner logs in' },
  { id: 2, title: 'SIM Disconnected & 90 Days Pass', subtitle: 'Quarantine window completes' },
  { id: 3, title: 'Priya buys recycled SIM', subtitle: 'Carrier increments Epoch #2' },
  { id: 4, title: 'Priya logs into QuickLife', subtitle: 'Compare Naive vs EpochGuard' },
];

function formatSimClock(iso: string | null): string {
  if (!iso) return 'Syncing clock...';
  const date = new Date(iso);
  return date.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
    timeZone: 'UTC',
  }) + ' UTC';
}

export function TopControlBar({
  backendOnline,
  simTime,
  protectionMode,
  privacyMode,
  guidedStep,
  busyAction,
  onToggleProtection,
  onTogglePrivacy,
  onAdvanceDays,
  onResetDemo,
  onRunGuidedStep,
}: TopControlBarProps) {
  const isProtected = protectionMode === 'EPOCHGUARD_PROTECTED';
  const isBlind = privacyMode === 'BLIND_SALTED_HASH';

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-950/90 backdrop-blur-md">
      <div className="mx-auto max-w-[1440px] px-4 py-3 sm:px-6">
        {/* Primary Command Row */}
        <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          {/* Brand & Live Status */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-400 shadow-glowCyan">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-lg font-bold tracking-tight text-white">EpochGuard Live Lab</h1>
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                    backendOnline
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                      : 'border-red-500/30 bg-red-500/10 text-red-300'
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      backendOnline ? 'animate-pulse bg-emerald-400' : 'bg-red-400'
                    }`}
                  />
                  {backendOnline ? 'Gateway Live' : 'Backend Offline'}
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Privacy-Preserving Recycled SIM &amp; Ownership Epoch Verification Gateway
              </p>
            </div>
          </div>

          {/* Toggles & Simulated Clock Controls */}
          <div className="flex flex-wrap items-center gap-2.5">
            {/* Global Protection Toggle */}
            <div
              className="flex items-center rounded-xl border border-slate-800 bg-slate-900/90 p-1"
              role="group"
              aria-label="Global Protection Mode"
            >
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={() => onToggleProtection('NAIVE_OTP')}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                  !isProtected
                    ? 'bg-red-500/20 text-red-300 ring-1 ring-red-500/50 shadow-glowRed'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                <span>Vulnerable: Naive SMS OTP</span>
              </button>
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={() => onToggleProtection('EPOCHGUARD_PROTECTED')}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                  isProtected
                    ? 'bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/50 shadow-glowEmerald'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                <span>Protected: EpochGuard Gateway</span>
              </button>
            </div>

            {/* Privacy Hashing Toggle */}
            <div
              className="flex items-center rounded-xl border border-slate-800 bg-slate-900/90 p-1"
              role="group"
              aria-label="Privacy Hashing Mode"
            >
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={() => onTogglePrivacy('BLIND_SALTED_HASH')}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                  isBlind
                    ? 'bg-cyan-500/20 text-cyan-300 ring-1 ring-cyan-500/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <EyeOff className="h-3.5 w-3.5" />
                <span>Blind Salted SHA-256</span>
              </button>
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={() => onTogglePrivacy('STANDARD_E164')}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                  !isBlind
                    ? 'bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Lock className="h-3.5 w-3.5" />
                <span>Standard E.164</span>
              </button>
            </div>

            {/* Simulated Clock + Time Travel */}
            <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900/90 px-2.5 py-1.5">
              <CalendarClock className="h-4 w-4 text-cyan-400" />
              <span className="font-mono text-xs text-slate-200">{formatSimClock(simTime)}</span>
              <div className="mx-1 h-4 w-px bg-slate-700" />
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={() => onAdvanceDays(30)}
                className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs font-medium text-slate-200 transition hover:border-cyan-500/50 hover:text-cyan-300 disabled:opacity-50"
              >
                <FastForward className="h-3 w-3" />
                +30 Days
              </button>
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={() => onAdvanceDays(90)}
                className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs font-medium text-slate-200 transition hover:border-cyan-500/50 hover:text-cyan-300 disabled:opacity-50"
              >
                <FastForward className="h-3 w-3" />
                +90 Days
              </button>
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={onResetDemo}
                className="inline-flex items-center gap-1 rounded-md border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20 disabled:opacity-50"
              >
                <RotateCcw className="h-3 w-3" />
                Reset Demo
              </button>
            </div>
          </div>
        </div>

        {/* Guided 1-Click Demo Stepper Banner */}
        <div className="mt-3 rounded-xl border border-slate-800/90 bg-slate-900/70 p-2.5">
          <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-center gap-2 px-1">
              <Activity className="h-4 w-4 text-cyan-400" />
              <span className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                Guided 1-Click Demo
              </span>
              {!isProtected && (
                <span className="inline-flex items-center gap-1 rounded-full bg-red-500/15 px-2 py-0.5 text-[11px] font-medium text-red-300">
                  <AlertTriangle className="h-3 w-3" />
                  Naive OTP Mode Active (Breach Demo)
                </span>
              )}
            </div>

            <div className="grid flex-1 grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {GUIDED_STEPS.map((step, index) => {
                const isDone = guidedStep > step.id;
                const isCurrent = guidedStep === step.id;
                return (
                  <button
                    key={step.id}
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() => onRunGuidedStep(step.id)}
                    className={`group flex items-center justify-between rounded-lg border px-2.5 py-1.5 text-left transition disabled:opacity-50 ${
                      isCurrent
                        ? 'border-cyan-500/60 bg-cyan-500/10 text-white'
                        : isDone
                          ? 'border-emerald-500/30 bg-emerald-500/5 text-emerald-200'
                          : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                    }`}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                          isDone
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : isCurrent
                              ? 'bg-cyan-500 text-slate-950'
                              : 'bg-slate-800 text-slate-400'
                        }`}
                      >
                        {isDone ? <CheckCircle2 className="h-3.5 w-3.5" /> : step.id}
                      </span>
                      <div className="min-w-0">
                        <div className="truncate text-xs font-semibold">
                          ({step.id}) {step.title}
                        </div>
                        <div className="truncate text-[10px] text-slate-400">{step.subtitle}</div>
                      </div>
                    </div>
                    {index < GUIDED_STEPS.length - 1 ? (
                      <ChevronRight className="ml-1 hidden h-3.5 w-3.5 shrink-0 text-slate-600 group-hover:text-cyan-400 sm:block" />
                    ) : (
                      <Play className="ml-1 hidden h-3 w-3 shrink-0 text-cyan-400 sm:block" />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
