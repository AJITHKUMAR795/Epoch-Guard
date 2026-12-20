import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertCircle, X } from 'lucide-react';
import { api, ApiError } from './api/client';
import { CarrierSimulatorPanel } from './components/CarrierSimulatorPanel';
import { ObservabilityDock, type ObservabilityTab } from './components/ObservabilityDock';
import { QuickLifePhoneMockup } from './components/QuickLifePhoneMockup';
import { TopControlBar } from './components/TopControlBar';
import type {
  AuthOutcomeResponse,
  CarrierNumber,
  EffectiveMnrlResponse,
  EmailAlert,
  GatewayAuditLogItem,
  NetworkTraceRecord,
  PrivacyMode,
  ProtectionMode,
  RequestOtpResponse,
} from './types/epochguard';

const HERO_NUMBER = '+919876543210';

export function App() {
  const [backendOnline, setBackendOnline] = useState(false);
  const [simTime, setSimTime] = useState<string | null>(null);
  const [numbers, setNumbers] = useState<CarrierNumber[]>([]);
  const [selectedE164, setSelectedE164] = useState<string>(HERO_NUMBER);
  const [mnrl, setMnrl] = useState<EffectiveMnrlResponse | null>(null);

  const [protectionMode, setProtectionMode] = useState<ProtectionMode>('EPOCHGUARD_PROTECTED');
  const [privacyMode, setPrivacyMode] = useState<PrivacyMode>('BLIND_SALTED_HASH');

  const [phoneInput, setPhoneInput] = useState<string>(HERO_NUMBER);
  const [deviceInput, setDeviceInput] = useState<string>('OnePlus 12 (QuickLife Android v4.18)');
  const [otpPrompt, setOtpPrompt] = useState<RequestOtpResponse | null>(null);
  const [authOutcome, setAuthOutcome] = useState<AuthOutcomeResponse | null>(null);

  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [carrierWarning, setCarrierWarning] = useState<string | null>(null);

  const [observabilityTab, setObservabilityTab] = useState<ObservabilityTab>('inspector');
  const [observabilityExpanded, setObservabilityExpanded] = useState(true);
  const [traceHistory, setTraceHistory] = useState<NetworkTraceRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<GatewayAuditLogItem[]>([]);
  const [emails, setEmails] = useState<EmailAlert[]>([]);
  const [seenEmailCount, setSeenEmailCount] = useState(0);

  const refreshAll = useCallback(async () => {
    try {
      const [health, numRes, mnrlRes, cfg, logsRes, emailsRes] = await Promise.all([
        api.getHealth(),
        api.getCarrierNumbers(),
        api.getEffectiveMnrl(),
        api.getQuickLifeConfig(),
        api.getGatewayAuditLogs(50),
        api.getBackupEmails(),
      ]);
      setBackendOnline(health.database_connected);
      setSimTime(numRes.simulated_current_time);
      setNumbers(numRes.numbers);
      setMnrl(mnrlRes);
      setProtectionMode(cfg.protection_mode);
      setPrivacyMode(cfg.privacy_mode);
      setAuditLogs(logsRes.logs);
      setEmails(emailsRes.emails);
    } catch (err) {
      setBackendOnline(false);
      const msg = err instanceof Error ? err.message : 'Unable to reach EpochGuard backend.';
      setErrorBanner(msg);
    }
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const heroNumber = useMemo(
    () => numbers.find((n) => n.e164_number === HERO_NUMBER) ?? null,
    [numbers]
  );

  const guidedStep = useMemo(() => {
    if (!heroNumber) return 1;
    if (heroNumber.ownership_epoch >= 2) {
      if (authOutcome && authOutcome.session_token) {
        return 5;
      }
      return 4;
    }
    if (heroNumber.status === 'DISCONNECTED_QUARANTINE') {
      return heroNumber.days_in_quarantine >= 90 ? 3 : 2;
    }
    if (authOutcome?.user?.full_name === 'Arjun Mehta' && authOutcome.session_token) {
      return 2;
    }
    return 1;
  }, [heroNumber, authOutcome]);

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusyAction(label);
    setErrorBanner(null);
    try {
      await fn();
    } catch (err) {
      if (err instanceof ApiError || err instanceof Error) {
        setErrorBanner(err.message);
      } else {
        setErrorBanner('Unexpected error while communicating with EpochGuard API.');
      }
    } finally {
      setBusyAction(null);
    }
  };

  const handleToggleProtection = (mode: ProtectionMode) =>
    void runAction('toggle-protection', async () => {
      const updated = await api.updateQuickLifeConfig({ protection_mode: mode });
      setProtectionMode(updated.protection_mode);
    });

  const handleTogglePrivacy = (mode: PrivacyMode) =>
    void runAction('toggle-privacy', async () => {
      const updated = await api.updateQuickLifeConfig({ privacy_mode: mode });
      setPrivacyMode(updated.privacy_mode);
    });

  const handleAdvanceDays = (days: number) =>
    void runAction('advance-clock', async () => {
      await api.advanceClock(days);
      await refreshAll();
    });

  const appendTrace = useCallback((phone: string, res: AuthOutcomeResponse) => {
    setTraceHistory((prev) => [
      {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        capturedAt: new Date().toISOString(),
        phoneNumber: phone,
        privacyMode: res.privacy_mode,
        protectionMode: res.protection_mode,
        accountStatus: res.account_status,
        trace: res.network_trace,
      },
      ...prev,
    ]);
  }, []);

  const unreadEmailCount =
    observabilityTab === 'inbox' && observabilityExpanded
      ? 0
      : Math.max(0, emails.length - seenEmailCount);

  useEffect(() => {
    if (observabilityTab === 'inbox' && observabilityExpanded) {
      setSeenEmailCount(emails.length);
    }
  }, [emails.length, observabilityTab, observabilityExpanded]);

  const handleResetDemo = () =>
    void runAction('reset-demo', async () => {
      await api.resetDemo();
      setAuthOutcome(null);
      setOtpPrompt(null);
      setCarrierWarning(null);
      setTraceHistory([]);
      setSeenEmailCount(0);
      setPhoneInput(HERO_NUMBER);
      setDeviceInput('OnePlus 12 (QuickLife Android v4.18)');
      setSelectedE164(HERO_NUMBER);
      await refreshAll();
    });

  const handleDisconnect = (e164: string) =>
    void runAction('disconnect', async () => {
      setCarrierWarning(null);
      await api.disconnectNumber(e164);
      await refreshAll();
    });

  const handleReactivate = (e164: string, subscriberName?: string) =>
    void runAction('reactivate', async () => {
      setCarrierWarning(null);
      await api.reactivateNumber(e164, subscriberName);
      await refreshAll();
    });

  const handleReassign = (e164: string, newSubscriber: string, forceBypass90d: boolean) =>
    void runAction('reassign', async () => {
      const res = await api.reassignNumber(e164, newSubscriber, forceBypass90d);
      setCarrierWarning(res.warning);
      setDeviceInput(`Pixel 9 (${newSubscriber.split(' ')[0]})`);
      await refreshAll();
    });

  const handleRequestOtp = (phone: string, device: string) =>
    void runAction('request-otp', async () => {
      const res = await api.requestOtp(phone, device);
      setOtpPrompt(res);
    });

  const handleVerifyOtp = (phone: string, otp: string, device: string) =>
    void runAction('verify-otp', async () => {
      const res = await api.verifyOtp(phone, otp, device);
      setAuthOutcome(res);
      appendTrace(phone, res);
      setOtpPrompt(null);
      await refreshAll();
    });

  const handleVerifyPin = (payload: {
    phone_number?: string;
    backup_email?: string;
    pin: string;
    device_name: string;
  }) =>
    void runAction('verify-pin', async () => {
      const res = await api.verifyPin(payload);
      setAuthOutcome(res);
      setOtpPrompt(null);
      await refreshAll();
    });

  const handleReportNotMyAccount = () =>
    void runAction('not-my-account', async () => {
      const res = await api.reportNotMyAccount(
        authOutcome?.session_token ?? null,
        phoneInput,
        deviceInput
      );
      setAuthOutcome(res);
      await refreshAll();
    });

  const handleRunGuidedStep = (step: number) =>
    void runAction(`guided-step-${step}`, async () => {
      setCarrierWarning(null);
      if (step === 1) {
        await api.resetDemo();
        const arjunDevice = 'OnePlus 12 (QuickLife Android v4.18)';
        setPhoneInput(HERO_NUMBER);
        setDeviceInput(arjunDevice);
        const otpRes = await api.requestOtp(HERO_NUMBER, arjunDevice);
        setOtpPrompt(otpRes);
        const loginRes = await api.verifyOtp(HERO_NUMBER, otpRes.dev_otp, arjunDevice);
        setAuthOutcome(loginRes);
        appendTrace(HERO_NUMBER, loginRes);
        setOtpPrompt(null);
      } else if (step === 2) {
        const latest = (await api.getCarrierNumbers()).numbers.find(
          (n) => n.e164_number === HERO_NUMBER
        );
        if (latest && latest.status === 'ACTIVE' && latest.ownership_epoch === 1) {
          await api.disconnectNumber(HERO_NUMBER);
        }
        const afterDisc = (await api.getCarrierNumbers()).numbers.find(
          (n) => n.e164_number === HERO_NUMBER
        );
        const remaining = Math.max(0, 90 - (afterDisc?.days_in_quarantine ?? 0));
        if (remaining > 0) {
          await api.advanceClock(remaining);
        }
        setAuthOutcome(null);
        setOtpPrompt(null);
      } else if (step === 3) {
        const currentNumbers = (await api.getCarrierNumbers()).numbers;
        const hero = currentNumbers.find((n) => n.e164_number === HERO_NUMBER);
        if (hero && hero.status === 'ACTIVE' && hero.ownership_epoch === 1) {
          await api.disconnectNumber(HERO_NUMBER);
          await api.advanceClock(90);
        } else if (
          hero &&
          hero.status === 'DISCONNECTED_QUARANTINE' &&
          hero.days_in_quarantine < 90
        ) {
          await api.advanceClock(90 - hero.days_in_quarantine);
        }
        const refreshed = (await api.getCarrierNumbers()).numbers.find(
          (n) => n.e164_number === HERO_NUMBER
        );
        if (refreshed && refreshed.status === 'DISCONNECTED_QUARANTINE') {
          await api.reassignNumber(HERO_NUMBER, 'Priya Nair', false);
        }
        setPhoneInput(HERO_NUMBER);
        setDeviceInput('Pixel 9 (Priya)');
        setAuthOutcome(null);
        setOtpPrompt(null);
      } else if (step === 4) {
        const currentHero = (await api.getCarrierNumbers()).numbers.find(
          (n) => n.e164_number === HERO_NUMBER
        );
        if (currentHero && currentHero.ownership_epoch < 2) {
          if (currentHero.status === 'ACTIVE') {
            await api.disconnectNumber(HERO_NUMBER);
          }
          const q = (await api.getCarrierNumbers()).numbers.find(
            (n) => n.e164_number === HERO_NUMBER
          );
          const needDays = Math.max(0, 90 - (q?.days_in_quarantine ?? 0));
          if (needDays > 0) {
            await api.advanceClock(needDays);
          }
          await api.reassignNumber(HERO_NUMBER, 'Priya Nair', false);
        }
        const priyaDevice = 'Pixel 9 (Priya)';
        setPhoneInput(HERO_NUMBER);
        setDeviceInput(priyaDevice);
        const otpRes = await api.requestOtp(HERO_NUMBER, priyaDevice);
        const verifyRes = await api.verifyOtp(HERO_NUMBER, otpRes.dev_otp, priyaDevice);
        setAuthOutcome(verifyRes);
        appendTrace(HERO_NUMBER, verifyRes);
        setOtpPrompt(null);
      }
      await refreshAll();
    });

  return (
    <div className="cyber-grid min-h-screen bg-slate-950 text-slate-100">
      <TopControlBar
        backendOnline={backendOnline}
        simTime={simTime}
        protectionMode={protectionMode}
        privacyMode={privacyMode}
        guidedStep={guidedStep}
        busyAction={busyAction}
        onToggleProtection={handleToggleProtection}
        onTogglePrivacy={handleTogglePrivacy}
        onAdvanceDays={handleAdvanceDays}
        onResetDemo={handleResetDemo}
        onRunGuidedStep={handleRunGuidedStep}
      />

      <main className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6">
        {errorBanner && (
          <div className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-950/70 px-4 py-3 text-xs text-red-200">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-red-400" />
              <span>{errorBanner}</span>
            </div>
            <button
              type="button"
              onClick={() => setErrorBanner(null)}
              className="rounded p-1 text-red-300 hover:bg-red-500/20"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Main Split-Screen Layout */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 lg:items-start">
          <CarrierSimulatorPanel
            numbers={numbers}
            selectedE164={selectedE164}
            mnrl={mnrl}
            busyAction={busyAction}
            carrierWarning={carrierWarning}
            onSelectNumber={(e164) => {
              setSelectedE164(e164);
              setPhoneInput(e164);
            }}
            onDisconnect={handleDisconnect}
            onReactivate={handleReactivate}
            onReassign={handleReassign}
          />

          <QuickLifePhoneMockup
            protectionMode={protectionMode}
            simTime={simTime}
            otpPrompt={otpPrompt}
            authOutcome={authOutcome}
            phoneInput={phoneInput}
            deviceInput={deviceInput}
            busyAction={busyAction}
            onPhoneInputChange={setPhoneInput}
            onDeviceInputChange={setDeviceInput}
            onRequestOtp={handleRequestOtp}
            onVerifyOtp={handleVerifyOtp}
            onVerifyPin={handleVerifyPin}
            onReportNotMyAccount={handleReportNotMyAccount}
            onSignOut={() => {
              setAuthOutcome(null);
              setOtpPrompt(null);
            }}
          />
        </div>

        {/* Bottom Observability Drawers / Tabs */}
        <ObservabilityDock
          activeTab={observabilityTab}
          isExpanded={observabilityExpanded}
          privacyMode={privacyMode}
          traceHistory={traceHistory}
          auditLogs={auditLogs}
          emails={emails}
          unreadEmailCount={unreadEmailCount}
          busyAction={busyAction}
          onSelectTab={(tab) => {
            setObservabilityTab(tab);
            setObservabilityExpanded(true);
            if (tab === 'inbox') {
              setSeenEmailCount(emails.length);
            }
          }}
          onToggleExpand={() => setObservabilityExpanded((prev) => !prev)}
          onRefreshTelemetry={() => void runAction('refresh-telemetry', refreshAll)}
          onRecoverArjunAccount={(backupEmail, pin) =>
            handleVerifyPin({
              backup_email: backupEmail,
              pin,
              device_name: 'Arjun Recovery Browser',
            })
          }
        />
      </main>
    </div>
  );
}

export default App;
