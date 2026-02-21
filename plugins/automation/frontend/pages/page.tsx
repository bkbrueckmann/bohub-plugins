"use client";

import { useCallback, useEffect, useState } from "react";
import PageHeader from "@/components/PageHeader";
import ModuleSectionNav from "@/components/ModuleSectionNav";
import ModuleDisabledPage from "@/components/ModuleDisabledPage";
import { useUiFeatureVisibility } from "@/lib/featureVisibility";
import { isFeatureVisible } from "@/lib/topNavigation";
import { useUiPreferences } from "@/lib/uiPreferences";

type LiveData = {
  metrics: { repair_jobs: number; drift_hosts: number };
  energy: { notification_count: number };
};

type ApiList = { total?: number; events?: Record<string, unknown>[]; actions?: Record<string, unknown>[] };
type SelfhealStatus = Record<string, unknown>;
type SelfhealHistory = { total: number; items: Record<string, unknown>[] };
type DetectResult = { total: number; issues: Record<string, unknown>[] };

const SECTION_ITEMS = [
  { id: "page-top", label: "↑ Nach oben" },
  { id: "a-state", label: "1. State-Übersicht" },
  { id: "b-selfheal", label: "2. Selfheal" },
  { id: "c-rules", label: "3. Regeln & Freigaben" },
  { id: "d-events", label: "4. Events" },
  { id: "e-raw", label: "5. Raw-Daten" },
];

const QUICK_LINKS = [
  { label: "Frontpage", href: "/" },
  { label: "Einstellungen", href: "/settings?tab=automation" },
  { label: "Storage", href: "/storage" },
  { label: "System", href: "/system" },
];

export default function AutomationLivePage() {
  const { navigationMode } = useUiPreferences();
  const { visibility } = useUiFeatureVisibility();
  const [live, setLive] = useState<LiveData | null>(null);
  const [rules, setRules] = useState<Record<string, unknown>[]>([]);
  const [events, setEvents] = useState<Record<string, unknown>[]>([]);
  const [pending, setPending] = useState<Record<string, unknown>[]>([]);
  const [selfhealStatus, setSelfhealStatus] = useState<SelfhealStatus | null>(null);
  const [selfhealHistory, setSelfhealHistory] = useState<SelfhealHistory | null>(null);
  const [detectResult, setDetectResult] = useState<DetectResult | null>(null);
  const [detecting, setDetecting] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const moduleEnabled = isFeatureVisible(visibility, "module.automation");

  useEffect(() => {
    if (!moduleEnabled) {
      return;
    }
    const load = async () => {
      try {
        const [l, r, e, p, ss, sh] = await Promise.all([
          fetch("/api/live-overview", { cache: "no-store", signal: AbortSignal.timeout(12000) }),
          fetch("/api/backend/api/autopilot/rules", { cache: "no-store", signal: AbortSignal.timeout(12000) }),
          fetch("/api/backend/api/autopilot/events?limit=100", { cache: "no-store", signal: AbortSignal.timeout(12000) }),
          fetch("/api/backend/api/autopilot/pending-approvals", {
            cache: "no-store",
            signal: AbortSignal.timeout(12000),
          }),
          fetch("/api/backend/api/selfheal/status", { cache: "no-store", signal: AbortSignal.timeout(12000) }),
          fetch("/api/backend/api/selfheal/history?limit=50", { cache: "no-store", signal: AbortSignal.timeout(12000) }),
        ]);
        if (!l.ok) throw new Error("Automation-Live-Daten nicht verfügbar");
        setLive((await l.json()) as LiveData);
        setRules(r.ok ? (((await r.json()) as Record<string, unknown>[]) ?? []) : []);
        setEvents(e.ok ? ((((await e.json()) as ApiList).events ?? []) as Record<string, unknown>[]) : []);
        setPending(p.ok ? ((((await p.json()) as ApiList).actions ?? []) as Record<string, unknown>[]) : []);
        setSelfhealStatus(ss.ok ? ((await ss.json()) as SelfhealStatus) : null);
        setSelfhealHistory(sh.ok ? ((await sh.json()) as SelfhealHistory) : null);
        setError("");
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Unbekannter Fehler");
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [moduleEnabled]);

  const runDetect = useCallback(async () => {
    setDetecting(true);
    try {
      const res = await fetch("/api/backend/api/selfheal/detect", {
        method: "POST",
        cache: "no-store",
        signal: AbortSignal.timeout(30000),
      });
      if (!res.ok) {
        let detail = "Detect fehlgeschlagen";
        try {
          const payload = (await res.json()) as { detail?: string };
          if (payload.detail) detail = payload.detail;
        } catch {
          // ignore
        }
        if (res.status === 401 || res.status === 403) {
          detail = "Detect fehlgeschlagen: API ist geschuetzt (Authentifizierung erforderlich).";
        }
        throw new Error(detail);
      }
      setDetectResult((await res.json()) as DetectResult);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Detect-Fehler");
    } finally {
      setDetecting(false);
    }
  }, []);

  if (!moduleEnabled) {
    return <ModuleDisabledPage title="Automation Live Monitor" moduleKey="module.automation" />;
  }

  return (
    <main id="page-top" className="relative min-h-screen bg-[#0a0b12] text-slate-100">
      <div className="pointer-events-none absolute inset-0">
        <div className="animated-backdrop" />
      </div>
      <div className="relative mx-auto max-w-7xl px-6 py-10">
        <PageHeader
          title="Automation Live Monitor"
          subtitle="Regeln, Freigaben, Selfheal und Events im Live-Betrieb"
          breadcrumbs={[{ label: "Automation Live Monitor" }]}
          />

        {error ? (
          <div className="mb-6 rounded-xl border border-red-400/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">{error}</div>
        ) : null}

        <div className={navigationMode === "top" ? "space-y-6" : "grid gap-6 lg:grid-cols-[260px_1fr]"}>
          <ModuleSectionNav
            items={SECTION_ITEMS}
            mode={navigationMode}
            quickLinks={QUICK_LINKS}
            isLoading={loading}
            loadingTitle="Lade Automation-Daten..."
            loadingDetail="Autopilot-Regeln, Selfheal-Status und Events werden synchronisiert."
          />

          <div className="space-y-6">
            {/* 1. State-Übersicht */}
            <section id="a-state" className="glass-card rounded-3xl p-6">
              <h2 className="text-lg font-semibold">1. State-Übersicht</h2>
              <div className="mt-4 grid gap-3 md:grid-cols-3">
                <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2 text-sm">Repair Jobs: {live?.metrics.repair_jobs ?? 0}</div>
                <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2 text-sm">Drift Hosts: {live?.metrics.drift_hosts ?? 0}</div>
                <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2 text-sm">Alerts: {live?.energy.notification_count ?? 0}</div>
              </div>
            </section>

            {/* 2. Selfheal */}
            <section id="b-selfheal" className="glass-card rounded-3xl p-6">
              <h2 className="text-lg font-semibold">2. Selfheal</h2>

              <div className="mt-4 grid gap-4 lg:grid-cols-2">
                <article className="rounded-xl border border-slate-700/60 bg-slate-900/40 p-4">
                  <p className="text-sm font-semibold text-slate-200">Status</p>
                  {selfhealStatus ? (
                    <pre className="mt-2 max-h-[14rem] overflow-auto text-xs text-slate-300">
                      {JSON.stringify(selfhealStatus, null, 2)}
                    </pre>
                  ) : (
                    <p className="mt-2 text-xs text-slate-400">Nicht verfügbar</p>
                  )}
                </article>

                <article className="rounded-xl border border-slate-700/60 bg-slate-900/40 p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-semibold text-slate-200">Issue Detection</p>
                    <button
                      onClick={runDetect}
                      disabled={detecting}
                      className="rounded-lg bg-cyan-500/20 px-3 py-1 text-xs font-medium text-cyan-300 transition hover:bg-cyan-500/30 disabled:opacity-50"
                    >
                      {detecting ? "Prüfe..." : "Jetzt prüfen"}
                    </button>
                  </div>
                  {detectResult ? (
                    <div className="mt-2">
                      <p className="text-xs text-slate-400">{detectResult.total} Issue(s) gefunden</p>
                      <pre className="mt-1 max-h-[10rem] overflow-auto text-xs text-slate-300">
                        {JSON.stringify(detectResult.issues, null, 2)}
                      </pre>
                    </div>
                  ) : (
                    <p className="mt-2 text-xs text-slate-400">Klicke &quot;Jetzt prüfen&quot; um Issues zu erkennen.</p>
                  )}
                </article>
              </div>

              <div className="mt-4">
                <p className="text-sm font-semibold text-slate-200">Letzte Aktionen ({selfhealHistory?.total ?? 0})</p>
                <div className="mt-2 max-h-[20rem] space-y-1 overflow-auto text-xs">
                  {(selfhealHistory?.items ?? []).map((item, idx) => (
                    <pre key={idx} className="rounded border border-slate-700/60 p-2 text-slate-300">
                      {JSON.stringify(item, null, 2)}
                    </pre>
                  ))}
                  {(selfhealHistory?.items ?? []).length === 0 ? (
                    <p className="text-slate-400">Keine Selfheal-Aktionen vorhanden.</p>
                  ) : null}
                </div>
              </div>
            </section>

            {/* 3. Regeln & Freigaben */}
            <section id="c-rules" className="glass-card rounded-3xl p-6">
              <h2 className="text-lg font-semibold">3. Regeln & Freigaben</h2>
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2 text-sm">Regeln gesamt: {rules.length}</div>
                <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2 text-sm">Pending Approvals: {pending.length}</div>
              </div>
            </section>

            {/* 4. Events */}
            <section id="d-events" className="glass-card rounded-3xl p-6">
              <h2 className="text-lg font-semibold">4. Events</h2>
              <div className="mt-3 max-h-[28rem] space-y-2 overflow-auto text-xs">
                {events.map((event, idx) => (
                  <pre key={idx} className="rounded border border-slate-700/60 p-2 text-slate-300">
                    {JSON.stringify(event, null, 2)}
                  </pre>
                ))}
                {events.length === 0 ? <p className="text-slate-400">Keine Events vorhanden.</p> : null}
              </div>
            </section>

            {/* 5. Raw-Daten */}
            <section id="e-raw" className="glass-card rounded-3xl p-6">
              <h2 className="text-lg font-semibold">5. Raw-Daten</h2>
              <div className="mt-3 grid gap-4 lg:grid-cols-2">
                <article className="rounded-xl border border-slate-700/60 bg-slate-950/40 p-3">
                  <p className="text-sm font-semibold text-slate-200">Rules</p>
                  <div className="mt-2 max-h-[18rem] overflow-auto text-xs text-slate-300">
                    <pre>{JSON.stringify(rules, null, 2)}</pre>
                  </div>
                </article>
                <article className="rounded-xl border border-slate-700/60 bg-slate-950/40 p-3">
                  <p className="text-sm font-semibold text-slate-200">Pending</p>
                  <div className="mt-2 max-h-[18rem] overflow-auto text-xs text-slate-300">
                    <pre>{JSON.stringify(pending, null, 2)}</pre>
                  </div>
                </article>
              </div>
            </section>
          </div>
        </div>
      </div>
    </main>
  );
}
