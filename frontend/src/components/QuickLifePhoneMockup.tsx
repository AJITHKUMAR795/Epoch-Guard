import { useState } from 'react';
import {
  AlertOctagon,
  BatteryCharging,
  Car,
  CheckCircle2,
  KeyRound,
  LogOut,
  Mail,
  MapPin,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Signal,
  Smartphone,
  Sparkles,
  UserX,
  Wifi,
} from 'lucide-react';
import type { AuthOutcomeResponse, ProtectionMode, RequestOtpResponse } from '../types/epochguard';

interface QuickLifePhoneMockupProps {
  protectionMode: ProtectionMode;
  simTime: string | null;
  otpPrompt: RequestOtpResponse | null;
  authOutcome: AuthOutcomeResponse | null;
  phoneInput: string;
  deviceInput: string;
  busyAction: string | null;
  onPhoneInputChange: (val: string) => void;
  onDeviceInputChange: (val: string) => void;
  onRequestOtp: (phone: string, device: string) => void;
  onVerifyOtp: (phone: string, otp: string, device: string) => void;
  onVerifyPin: (payload: {
    phone_number?: string;
    backup_email?: string;
    pin: string;
    device_name: string;
  }) => void;
  onReportNotMyAccount: () => void;
  onSignOut: () => void;
}

function formatTimeShort(iso: string | null): string {
  if (!iso) return '09:41';
  const dt = new Date(iso);
  return dt.toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'UTC',
  });
}

export function QuickLifePhoneMockup({
  protectionMode,
  simTime,
  otpPrompt,
  authOutcome,
  phoneInput,
  deviceInput,
  busyAction,
  onPhoneInputChange,
  onDeviceInputChange,
  onRequestOtp,
  onVerifyOtp,
  onVerifyPin,
  onReportNotMyAccount,
  onSignOut,
}: QuickLifePhoneMockupProps) {
  const [otpInput, setOtpInput] = useState('');
  const [pinInput, setPinInput] = useState('');
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [recoveryEmail, setRecoveryEmail] = useState('arjun.mehta@example.com');

  const isLoggedIn = Boolean(authOutcome && authOutcome.session_token && authOutcome.user);
  const isStepUp = Boolean(authOutcome?.step_up_required);

  return (
    <section className="flex flex-col items-center justify-start rounded-2xl border border-slate-800/90 bg-slate-900/60 p-5 shadow-xl">
      {/* Panel Header */}
      <div className="mb-4 flex w-full flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-emerald-500/30 bg-emerald-500/10 text-emerald-400">
            <Smartphone className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
              QuickLife Consumer App (Mobile Mockup)
            </h2>
            <p className="text-xs text-slate-400">Rides &amp; Groceries • Mode: {protectionMode}</p>
          </div>
        </div>
        {isLoggedIn && (
          <button
            type="button"
            onClick={() => {
              setOtpInput('');
              onSignOut();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-300 transition hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" />
            Switch User / Sign Out
          </button>
        )}
      </div>

      {/* Realistic Smartphone Frame */}
      <div className="relative w-full max-w-[390px] rounded-[2.5rem] border-[6px] border-slate-800 bg-slate-950 p-3 shadow-2xl ring-1 ring-slate-700/60">
        {/* Top Speaker / Dynamic Island */}
        <div className="mx-auto mb-2 flex h-6 w-28 items-center justify-center rounded-full bg-slate-900 ring-1 ring-slate-800">
          <div className="h-2 w-2 rounded-full bg-slate-700" />
        </div>

        {/* Status Bar */}
        <div className="flex items-center justify-between px-3 pb-2 text-[11px] font-medium text-slate-300">
          <span className="font-mono">{formatTimeShort(simTime)}</span>
          <div className="flex items-center gap-1.5 text-slate-400">
            <Signal className="h-3.5 w-3.5" />
            <span className="text-[10px]">5G</span>
            <Wifi className="h-3.5 w-3.5" />
            <BatteryCharging className="h-3.5 w-3.5 text-emerald-400" />
          </div>
        </div>

        {/* Phone Screen Viewport */}
        <div className="relative flex min-h-[540px] flex-col overflow-hidden rounded-[1.75rem] border border-slate-800 bg-slate-900/95">
          {/* App Brand Bar */}
          <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950/90 px-4 py-3">
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-500 to-emerald-500 text-slate-950">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <div className="text-sm font-bold leading-none text-white">QuickLife</div>
                <div className="text-[10px] text-slate-400">Rides • Instant Groceries</div>
              </div>
            </div>
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                protectionMode === 'EPOCHGUARD_PROTECTED'
                  ? 'bg-emerald-500/15 text-emerald-300'
                  : 'bg-red-500/15 text-red-300'
              }`}
            >
              {protectionMode === 'EPOCHGUARD_PROTECTED' ? 'EpochGuard ON' : 'Naive OTP'}
            </span>
          </div>

          {/* Simulated SMS Notification Toast */}
          {otpPrompt && !isLoggedIn && (
            <div className="mx-3 mt-3 animate-pulse rounded-xl border border-cyan-500/40 bg-slate-950/95 p-2.5 shadow-lg">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <MessageSquare className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                  <div className="text-xs">
                    <div className="font-semibold text-cyan-200">SMS • QL-AUTH</div>
                    <p className="text-slate-300">
                      Your QuickLife OTP is{' '}
                      <span className="font-mono font-bold text-white">{otpPrompt.dev_otp}</span>
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setOtpInput(otpPrompt.dev_otp)}
                  className="shrink-0 rounded-md bg-cyan-500/20 px-2 py-1 text-[10px] font-semibold text-cyan-200 hover:bg-cyan-500/30"
                >
                  Fill {otpPrompt.dev_otp}
                </button>
              </div>
            </div>
          )}

          {/* Screen Body */}
          <div className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
            {!isLoggedIn && !isStepUp && !recoveryMode && (
              <div className="flex flex-1 flex-col justify-between gap-4">
                <div className="space-y-3">
                  <div>
                    <h3 className="text-base font-bold text-white">Sign in with Mobile Number</h3>
                    <p className="mt-0.5 text-xs text-slate-400">
                      Enter your SIM number to book rides or order groceries.
                    </p>
                  </div>

                  <div>
                    <label
                      htmlFor="ql-phone-input"
                      className="mb-1 block text-[11px] font-medium text-slate-400"
                    >
                      Mobile Number (E.164)
                    </label>
                    <input
                      id="ql-phone-input"
                      type="text"
                      value={phoneInput}
                      onChange={(e) => onPhoneInputChange(e.target.value)}
                      className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-white focus:border-cyan-500 focus:outline-none"
                      placeholder="+919876543210"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="ql-device-input"
                      className="mb-1 block text-[11px] font-medium text-slate-400"
                    >
                      Device Name
                    </label>
                    <input
                      id="ql-device-input"
                      type="text"
                      value={deviceInput}
                      onChange={(e) => onDeviceInputChange(e.target.value)}
                      className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
                    />
                  </div>

                  <button
                    type="button"
                    disabled={Boolean(busyAction) || !phoneInput.trim()}
                    onClick={() => onRequestOtp(phoneInput.trim(), deviceInput.trim())}
                    className="w-full rounded-xl border border-cyan-500/40 bg-cyan-500/15 py-2.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25 disabled:opacity-50"
                  >
                    Request OTP
                  </button>

                  <div className="border-t border-slate-800 pt-3">
                    <label
                      htmlFor="ql-otp-input"
                      className="mb-1 block text-[11px] font-medium text-slate-400"
                    >
                      Enter 6-Digit OTP
                    </label>
                    <div className="flex gap-2">
                      <input
                        id="ql-otp-input"
                        type="text"
                        value={otpInput}
                        onChange={(e) => setOtpInput(e.target.value)}
                        className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm tracking-widest text-white focus:border-emerald-500 focus:outline-none"
                        placeholder="123456"
                      />
                      <button
                        type="button"
                        disabled={Boolean(busyAction) || !(otpInput || otpPrompt?.dev_otp)}
                        onClick={() =>
                          onVerifyOtp(
                            phoneInput.trim(),
                            (otpInput || otpPrompt?.dev_otp || '123456').trim(),
                            deviceInput.trim()
                          )
                        }
                        className="rounded-xl bg-emerald-500 px-4 py-2 text-xs font-bold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-40"
                      >
                        Login
                      </button>
                    </div>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => setRecoveryMode(true)}
                  className="flex items-center justify-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950/70 py-2 text-[11px] font-medium text-slate-400 hover:text-cyan-300"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                  Lost SIM? Recover via Backup Email + PIN
                </button>
              </div>
            )}

            {/* Step-Up PIN or Backup Email Recovery Screen */}
            {!isLoggedIn && (isStepUp || recoveryMode) && (
              <div className="space-y-3">
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                  <div className="font-semibold">
                    {isStepUp
                      ? 'Step-Up Verification Required'
                      : 'Decoupled Account Recovery (Backup Email + PIN)'}
                  </div>
                  <p className="mt-1 text-[11px] text-amber-200/80">
                    {isStepUp
                      ? authOutcome?.message
                      : 'Arjun Mehta can always access his preserved account using arjun.mehta@example.com + PIN 4829.'}
                  </p>
                </div>

                {recoveryMode && (
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-400">
                      Backup Email
                    </label>
                    <input
                      type="email"
                      value={recoveryEmail}
                      onChange={(e) => setRecoveryEmail(e.target.value)}
                      className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-cyan-500 focus:outline-none"
                    />
                  </div>
                )}

                <div>
                  <label className="mb-1 block text-[11px] font-medium text-slate-400">
                    QuickLife Security PIN
                  </label>
                  <input
                    type="password"
                    value={pinInput}
                    onChange={(e) => setPinInput(e.target.value)}
                    placeholder="4829"
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm tracking-widest text-white focus:border-cyan-500 focus:outline-none"
                  />
                </div>

                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={Boolean(busyAction) || !pinInput.trim()}
                    onClick={() =>
                      onVerifyPin({
                        phone_number: recoveryMode ? undefined : phoneInput.trim(),
                        backup_email: recoveryMode ? recoveryEmail.trim() : undefined,
                        pin: pinInput.trim(),
                        device_name: deviceInput.trim(),
                      })
                    }
                    className="flex-1 rounded-xl bg-cyan-500 py-2 text-xs font-bold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
                  >
                    Verify PIN
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setRecoveryMode(false);
                      onSignOut();
                    }}
                    className="rounded-xl border border-slate-700 px-3 py-2 text-xs text-slate-300"
                  >
                    Back
                  </button>
                </div>
              </div>
            )}

            {/* Logged-In Experience */}
            {isLoggedIn && authOutcome && authOutcome.user && (
              <div className="space-y-3">
                {/* Vivid Red Breach Banner (NAIVE_OTP) */}
                {authOutcome.security_breach_detected && (
                  <div className="rounded-xl border border-red-500/60 bg-red-950/70 p-3 shadow-glowRed">
                    <div className="flex items-start gap-2">
                      <AlertOctagon className="mt-0.5 h-5 w-5 shrink-0 text-red-400" />
                      <div className="text-xs">
                        <div className="font-bold uppercase tracking-wide text-red-300">
                          IDENTITY LEAK DETECTED
                        </div>
                        <p className="mt-0.5 text-red-200/90">
                          Naive OTP ignored SIM recycling! You inherited{' '}
                          <span className="font-semibold text-white">
                            {authOutcome.user.full_name}
                          </span>
                          &apos;s private Bengaluru addresses &amp; order history.
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={Boolean(busyAction)}
                      onClick={onReportNotMyAccount}
                      className="mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-lg bg-red-500 px-3 py-1.5 text-xs font-bold text-white transition hover:bg-red-400 disabled:opacity-50"
                    >
                      <UserX className="h-3.5 w-3.5" />
                      Not My Account (Emergency Decouple)
                    </button>
                  </div>
                )}

                {/* Vivid Green EpochGuard Protected Banner */}
                {!authOutcome.security_breach_detected &&
                  (authOutcome.decoupled_previous_owner || authOutcome.new_account_provisioned) && (
                    <div className="rounded-xl border border-emerald-500/50 bg-emerald-950/60 p-3 shadow-glowEmerald">
                      <div className="flex items-start gap-2">
                        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
                        <div className="text-xs">
                          <div className="font-bold uppercase tracking-wide text-emerald-300">
                            EPOCHGUARD PROTECTED — CLEAN ACCOUNT CREATED
                          </div>
                          <p className="mt-0.5 text-emerald-100/90">
                            Zero leaked orders or addresses. A fresh profile was provisioned at
                            Epoch #{authOutcome.linked_phone?.verified_epoch ?? 2}.
                          </p>
                          {authOutcome.backup_email_alert_sent && (
                            <div className="mt-1.5 inline-flex items-center gap-1 rounded-md bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-200">
                              <Mail className="h-3 w-3" />
                              Previous owner notified via backup email
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                {/* Standard Verified Owner Banner */}
                {!authOutcome.security_breach_detected &&
                  !authOutcome.decoupled_previous_owner &&
                  !authOutcome.new_account_provisioned && (
                    <div className="flex items-center gap-2 rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-2.5 text-xs text-cyan-200">
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-cyan-400" />
                      <span>
                        Verified Owner Session • Epoch #{authOutcome.linked_phone?.verified_epoch ?? 1}
                      </span>
                    </div>
                  )}

                {/* Profile Card */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="text-xs font-bold text-white">{authOutcome.user.full_name}</div>
                      <div className="font-mono text-[10px] text-slate-400">
                        UUID: {authOutcome.user.user_uuid.slice(0, 14)}...
                      </div>
                    </div>
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                      {authOutcome.linked_phone?.phone_number || 'Email Recovery'}
                    </span>
                  </div>
                </div>

                {/* Saved Addresses */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3">
                  <div className="mb-2 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    <span className="flex items-center gap-1">
                      <MapPin className="h-3.5 w-3.5 text-cyan-400" />
                      Saved Addresses
                    </span>
                    <span className="font-mono">{authOutcome.addresses.length}</span>
                  </div>
                  {authOutcome.addresses.length > 0 ? (
                    <div className="space-y-1.5">
                      {authOutcome.addresses.map((addr) => (
                        <div
                          key={addr.id}
                          className={`rounded-lg border p-2 text-[11px] ${
                            authOutcome.security_breach_detected
                              ? 'border-red-500/30 bg-red-500/5 text-red-100'
                              : 'border-slate-800 bg-slate-900/70 text-slate-200'
                          }`}
                        >
                          <span className="font-bold">{addr.label}: </span>
                          <span className="text-slate-300">{addr.full_address}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="py-2 text-center text-[11px] text-slate-500">
                      0 saved addresses (Clean profile)
                    </div>
                  )}
                </div>

                {/* Recent Orders */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3">
                  <div className="mb-2 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    <span className="flex items-center gap-1">
                      <ShoppingBag className="h-3.5 w-3.5 text-emerald-400" />
                      Recent Rides &amp; Groceries
                    </span>
                    <span className="font-mono">{authOutcome.orders.length}</span>
                  </div>
                  {authOutcome.orders.length > 0 ? (
                    <div className="space-y-1.5">
                      {authOutcome.orders.map((order) => (
                        <div
                          key={order.id}
                          className={`flex items-start justify-between gap-2 rounded-lg border p-2 text-[11px] ${
                            authOutcome.security_breach_detected
                              ? 'border-red-500/30 bg-red-500/5 text-red-100'
                              : 'border-slate-800 bg-slate-900/70 text-slate-200'
                          }`}
                        >
                          <div className="flex items-start gap-1.5">
                            {order.service_type === 'RIDE' ? (
                              <Car className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" />
                            ) : (
                              <ShoppingBag className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                            )}
                            <span>{order.summary}</span>
                          </div>
                          <span className="shrink-0 font-mono font-semibold text-white">
                            ₹{Number(order.amount_inr).toFixed(0)}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="py-2 text-center text-[11px] text-slate-500">
                      0 previous orders (Zero history exposed)
                    </div>
                  )}
                </div>

                {/* Alert indicator if Naive Breach */}
                {authOutcome.security_breach_detected && (
                  <div className="flex items-center gap-1.5 text-[10px] text-red-300">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    <span>Switch to Protected Mode &amp; Reset Demo to see EpochGuard block this.</span>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Bottom Home Indicator */}
        <div className="mx-auto mt-2.5 h-1 w-24 rounded-full bg-slate-700" />
      </div>
    </section>
  );
}
