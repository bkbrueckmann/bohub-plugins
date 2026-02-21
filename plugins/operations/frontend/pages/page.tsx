"use client";

import { useEffect, useMemo, useState } from "react";
import PageHeader from "@/components/PageHeader";
import ModuleSectionNav from "@/components/ModuleSectionNav";
import ModuleDisabledPage from "@/components/ModuleDisabledPage";
import { useUiFeatureVisibility } from "@/lib/featureVisibility";
import { isFeatureVisible } from "@/lib/topNavigation";
import { useUiPreferences } from "@/lib/uiPreferences";

type Probe = {
  id: string;
  title: string;
  path: string;
  method: "GET" | "POST";
  body?: unknown;
  featureKey: string;
};

type ProbeResult = {
  id: string;
  ok: boolean;
  statusCode: number | null;
  detail: string;
  durationMs: number;
};

type DetailModule = {
  id: string;
  title: string;
  path: string;
  method: "GET" | "POST";
  body?: unknown;
  featureKey: string;
};

type DetailResult = {
  ok: boolean;
  statusCode: number | null;
  summary: string;
  preview: string[];
  raw: string;
  payload: unknown;
};

const PROBES: Probe[] = [
  { id: "backups", title: "Backups", path: "/api/backend/api/backups/audit", method: "GET", featureKey: "feature.operations.backups" },
  { id: "backups-registry", title: "Backups Registry", path: "/api/backend/api/backups/registry", method: "GET", featureKey: "feature.operations.backups_registry" },
  { id: "backup-encryption", title: "Backup Encryption", path: "/api/backend/api/backups/encryption-status", method: "GET", featureKey: "feature.operations.backup_encryption" },
  { id: "chat", title: "Chat", path: "/api/backend/api/chat/message", method: "POST", body: {}, featureKey: "feature.operations.chat" },
  { id: "cve", title: "CVE", path: "/api/backend/api/cve/scan", method: "GET", featureKey: "feature.operations.cve" },
  { id: "cve-watcher", title: "CVE Watcher", path: "/api/backend/api/cve/daily-scan", method: "POST", body: {}, featureKey: "feature.operations.cve_watcher" },
  { id: "finance", title: "Finance", path: "/api/backend/api/finance/integration/snapshot", method: "GET", featureKey: "feature.operations.finance" },
  { id: "logs", title: "Logs", path: "/api/backend/api/logs/parse", method: "POST", body: { text: "probe", year: 2026 }, featureKey: "feature.operations.logs" },
  { id: "privacy", title: "Privacy", path: "/api/backend/api/privacy/scan", method: "POST", body: { source_id: "probe", text: "max.mustermann@example.org" }, featureKey: "feature.operations.privacy" },
  { id: "repair", title: "Repair", path: "/api/backend/api/repair/detect", method: "POST", body: [], featureKey: "feature.operations.repair" },
  { id: "solar", title: "Solar", path: "/api/backend/api/solar/forecast?hours=6", method: "GET", featureKey: "feature.operations.solar" },
  { id: "solar-scheduler", title: "Solar Scheduler", path: "/api/backend/api/solar/schedule", method: "POST", body: ["warmwasser", "ladezyklus"], featureKey: "feature.operations.solar_scheduler" },
  { id: "updates-check", title: "Updates Check", path: "/api/backend/api/updates/check", method: "GET", featureKey: "feature.operations.updates_check" },
  { id: "updates-rollback", title: "Updates Rollback", path: "/api/backend/api/updates/rollback-history?limit=5", method: "GET", featureKey: "feature.operations.update_rollback" },
  { id: "selfheal-engine", title: "Selfheal Engine", path: "/api/backend/api/selfheal/status", method: "GET", featureKey: "feature.operations.selfheal_engine" },
  { id: "snapshot-context", title: "Snapshot Context", path: "/api/backend/snapshots/context-probe", method: "POST", body: {}, featureKey: "feature.operations.snapshot_context" },
  { id: "ai-life-wiring", title: "AI Life Wiring", path: "/api/backend/api/ai-life/wiring-check", method: "GET", featureKey: "feature.operations.ai_life_wiring" },
  { id: "legacy-wiring", title: "Legacy Wiring", path: "/api/backend/api/digital-legacy/wiring-check", method: "GET", featureKey: "feature.operations.legacy_wiring" },
];

const DETAIL_MODULES: DetailModule[] = [
  { id: "cve", title: "CVE Ergebnisse", path: "/api/backend/api/cve/scan", method: "GET", featureKey: "feature.operations.cve" },
  { id: "backups", title: "Backups Uebersicht", path: "/api/backend/api/backups/audit", method: "GET", featureKey: "feature.operations.backups" },
  { id: "updates", title: "Update Status", path: "/api/backend/api/updates/check", method: "GET", featureKey: "feature.operations.updates_check" },
  { id: "selfheal", title: "Selfheal Status", path: "/api/backend/api/selfheal/status", method: "GET", featureKey: "feature.operations.selfheal_engine" },
  { id: "solar", title: "Solar Prognose", path: "/api/backend/api/solar/forecast?hours=12", method: "GET", featureKey: "feature.operations.solar" },
];

function isReachableStatus(code: number): boolean {
  return code >= 200 && code < 300 || code === 401 || code === 403 || code === 405 || code === 422;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (typeof value === "object" && value !== null) {
    return value as Record<string, unknown>;
  }
  return null;
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

type CveFinding = {
  package: string;
  severity: string;
  summary: string;
  cve_id?: string | null;
  fixed_version?: string | null;
};

function cveFindingsFromPayload(payload: unknown): CveFinding[] {
  const record = asRecord(payload);
  const findings = asArray(record?.findings);
  return findings
    .map((item) => {
      const rec = asRecord(item);
      return {
        package: String(rec?.package ?? "--"),
        severity: String(rec?.severity ?? "unknown"),
        summary: String(rec?.summary ?? ""),
        cve_id: rec?.cve_id == null ? null : String(rec.cve_id),
        fixed_version: rec?.fixed_version == null ? null : String(rec.fixed_version),
      } satisfies CveFinding;
    })
    .filter((item) => item.summary.trim().length > 0 || item.package !== "--");
}

function severityTone(severity: string): string {
  const normalized = severity.trim().toLowerCase();
  if (normalized.includes("critical") || normalized.includes("kritisch")) {
    return "border-red-300/40 bg-red-500/20 text-red-100";
  }
  if (normalized.includes("high") || normalized.includes("hoch")) {
    return "border-orange-300/40 bg-orange-500/20 text-orange-100";
  }
  if (normalized.includes("medium") || normalized.includes("mittel")) {
    return "border-amber-300/40 bg-amber-500/20 text-amber-100";
  }
  if (normalized.includes("low") || normalized.includes("niedrig")) {
    return "border-emerald-300/40 bg-emerald-500/20 text-emerald-100";
  }
  return "border-slate-300/30 bg-slate-700/40 text-slate-100";
}

function buildDetailPreview(id: string, payload: unknown): { summary: string; preview: string[] } {
  const record = asRecord(payload);
  if (!record) {
    return { summary: "Keine strukturierten Daten", preview: [] };
  }

  if (id === "cve") {
    const findings = asArray(record.findings);
    const totalPackages = asNumber(record.total_packages) ?? 0;
    const critical = findings.filter((item) => {
      const rec = asRecord(item);
      const sev = String(rec?.severity ?? "").toLowerCase();
      return sev.includes("critical") || sev.includes("hoch") || sev.includes("high");
    }).length;
    const preview = findings.slice(0, 3).map((item) => {
      const rec = asRecord(item);
      return `${String(rec?.package ?? "--")} | ${String(rec?.severity ?? "--")} | ${String(rec?.cve_id ?? "-")}`;
    });
    return {
      summary: `Pakete: ${totalPackages} | Findings: ${findings.length} | Kritisch/Hoch: ${critical}`,
      preview,
    };
  }

  if (id === "backups") {
    const total = asNumber(record.total) ?? 0;
    const jobs = asArray(record.jobs);
    const healthy = jobs.filter((item) => asRecord(item)?.healthy === true).length;
    const preview = jobs.slice(0, 3).map((item) => {
      const rec = asRecord(item);
      return `${String(rec?.backup_name ?? "--")} | healthy=${String(rec?.healthy ?? "--")} | ${String(rec?.detail ?? "")}`;
    });
    return {
      summary: `Jobs: ${total} | Gesund: ${healthy}/${jobs.length}`,
      preview,
    };
  }

  if (id === "updates") {
    const currentVersion = String(record.current_version ?? "--");
    const latestVersion = String(record.latest_version ?? "--");
    const channel = String(record.channel ?? "--");
    const updateAvailable = record.update_available === true ? "ja" : "nein";
    return {
      summary: `Aktuell: ${currentVersion} | Latest: ${latestVersion} | Channel: ${channel} | Update: ${updateAvailable}`,
      preview: [String(record.message ?? "")].filter(Boolean),
    };
  }

  if (id === "selfheal") {
    const enabled = record.enabled === true ? "ja" : "nein";
    const rulesCount = asNumber(record.rules_count) ?? 0;
    const historyCount = asNumber(record.history_count) ?? 0;
    const availableActions = asArray(record.available_actions);
    const preview = availableActions.slice(0, 5).map((item) => String(item));
    return {
      summary: `Enabled: ${enabled} | Regeln: ${rulesCount} | Historie: ${historyCount}`,
      preview,
    };
  }

  if (id === "solar") {
    const hours = asNumber(record.hours) ?? 0;
    const forecast = asArray(record.forecast);
    const peak = forecast.reduce<number>((max, item) => {
      const rec = asRecord(item);
      const power = asNumber(rec?.power_watts);
      return power != null && power > max ? power : max;
    }, 0);
    const preview = forecast.slice(0, 3).map((item) => {
      const rec = asRecord(item);
      return `${String(rec?.start ?? "--")} | ${String(rec?.power_watts ?? "--")} W | ${String(rec?.energy_kwh ?? "--")} kWh`;
    });
    return {
      summary: `Stunden: ${hours} | Punkte: ${forecast.length} | Peak: ${peak} W`,
      preview,
    };
  }

  return { summary: "Detaildaten geladen", preview: [] };
}

export default function OperationsPage() {
  const { navigationMode } = useUiPreferences();
  const { visibility } = useUiFeatureVisibility();
  const moduleEnabled = isFeatureVisible(visibility, "module.operations");
  const [loading, setLoading] = useState(true);
  const [results, setResults] = useState<Record<string, ProbeResult>>({});
  const [detailResults, setDetailResults] = useState<Record<string, DetailResult>>({});
  const [detailsLoading, setDetailsLoading] = useState(true);

  const visibleProbes = useMemo(
    () => PROBES.filter((probe) => isFeatureVisible(visibility, probe.featureKey)),
    [visibility]
  );

  const sectionTabs = useMemo(
    () => [
      { id: "ops-top", label: "Nach oben" },
      { id: "ops-overview", label: "Ueberblick" },
      { id: "ops-details", label: "Detailansicht (5)" },
      ...visibleProbes.map((probe) => ({ id: `ops-${probe.id}`, label: probe.title })),
    ],
    [visibleProbes]
  );

  const visibleDetailModules = useMemo(
    () => DETAIL_MODULES.filter((item) => isFeatureVisible(visibility, item.featureKey)),
    [visibility]
  );

  useEffect(() => {
    if (!moduleEnabled) {
      setLoading(false);
      return;
    }
    let active = true;
    const run = async () => {
      setLoading(true);
      setDetailsLoading(true);
      const nextResults: Record<string, ProbeResult> = {};
      const nextDetails: Record<string, DetailResult> = {};
      await Promise.all(
        visibleProbes.map(async (probe) => {
          const started = Date.now();
          try {
            const response = await fetch(probe.path, {
              method: probe.method,
              cache: "no-store",
              headers: probe.method === "POST" ? { "content-type": "application/json" } : undefined,
              body: probe.method === "POST" ? JSON.stringify(probe.body ?? {}) : undefined,
              signal: AbortSignal.timeout(12000),
            });
            nextResults[probe.id] = {
              id: probe.id,
              ok: isReachableStatus(response.status),
              statusCode: response.status,
              detail: response.ok ? "Erreichbar" : "Erreichbar mit API-Fehlerstatus",
              durationMs: Date.now() - started,
            };
          } catch {
            nextResults[probe.id] = {
              id: probe.id,
              ok: false,
              statusCode: null,
              detail: "Nicht erreichbar",
              durationMs: Date.now() - started,
            };
          }
        })
      );
      await Promise.all(
        visibleDetailModules.map(async (item) => {
          try {
            const response = await fetch(item.path, {
              method: item.method,
              cache: "no-store",
              headers: item.method === "POST" ? { "content-type": "application/json" } : undefined,
              body: item.method === "POST" ? JSON.stringify(item.body ?? {}) : undefined,
              signal: AbortSignal.timeout(15000),
            });
            const text = await response.text();
            const payload = text ? JSON.parse(text) : {};
            const detail = buildDetailPreview(item.id, payload);
            nextDetails[item.id] = {
              ok: isReachableStatus(response.status),
              statusCode: response.status,
              summary: detail.summary,
              preview: detail.preview,
              raw: text.slice(0, 4000),
              payload,
            };
          } catch (err) {
            nextDetails[item.id] = {
              ok: false,
              statusCode: null,
              summary: "Detaildaten nicht verfuegbar",
              preview: [err instanceof Error ? err.message : "Unbekannter Fehler"],
              raw: "",
              payload: null,
            };
          }
        })
      );
      if (!active) {
        return;
      }
      setResults(nextResults);
      setDetailResults(nextDetails);
      setLoading(false);
      setDetailsLoading(false);
    };
    void run();
    return () => {
      active = false;
    };
  }, [moduleEnabled, visibleProbes, visibleDetailModules]);

  if (!moduleEnabled) {
    return <ModuleDisabledPage title="Operations API Hub" moduleKey="module.operations" />;
  }

  const okCount = visibleProbes.filter((probe) => results[probe.id]?.ok).length;

  return (
    <main id="ops-top" className="relative min-h-screen bg-[#0a0b12] text-slate-100">
      <div className="pointer-events-none absolute inset-0">
        <div className="animated-backdrop" />
        <div className="absolute -left-24 top-[-20%] h-[28rem] w-[28rem] rounded-full bg-cyan-400/20 blur-[160px]" />
        <div className="absolute right-[-10%] top-8 h-[30rem] w-[30rem] rounded-full bg-pink-500/20 blur-[180px]" />
        <div className="absolute bottom-[-30%] left-[30%] h-[36rem] w-[36rem] rounded-full bg-amber-300/20 blur-[200px]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-6 py-10">
        <PageHeader
          title="Operations API Hub"
          subtitle="Sichtbarkeit und Erreichbarkeit der bisher ungenutzten API-Module."
          breadcrumbs={[{ label: "Operations API Hub" }]}
          actions={
            <div className="rounded-full border border-cyan-300/40 bg-cyan-500/10 px-4 py-2 text-sm font-semibold text-cyan-100">
              {loading ? "Pruefe..." : `${okCount}/${visibleProbes.length} erreichbar`}
            </div>
          }
        />

        <div className={navigationMode === "top" ? "space-y-6" : "grid gap-6 lg:grid-cols-[260px_1fr]"}>
          <ModuleSectionNav
            items={sectionTabs}
            mode={navigationMode}
          title="Operations Kontrolle"
            quickLinks={[
              { label: "Frontpage", href: "/" },
              { label: "Einstellungen", href: "/settings?tab=operations" },
              { label: "System", href: "/system" },
            ]}
            isLoading={loading}
            loadingTitle="API-Checks laufen"
            loadingDetail="Endpoints werden gegen Backend-Proxies getestet."
          />

          <div className="space-y-6">
            <section id="ops-overview" className="glass-card rounded-3xl p-6">
              <h2 className="text-lg font-semibold">Ueberblick</h2>
              <p className="mt-2 text-sm text-slate-300">
                Diese Seite bindet die zuvor unreferenzierten Router an das Frontend an. Statuscodes 401/403/405/422
                gelten hier als erreichbar, weil der Router technisch antwortet.
              </p>
            </section>

            <section id="ops-details" className="glass-card rounded-3xl p-6">
              <h2 className="text-lg font-semibold">Detailansicht fuer 5 neue Module</h2>
              <p className="mt-2 text-sm text-slate-300">
                Echte Inhaltsansicht fuer CVE, Backups, Updates, Selfheal und Solar mit Kurz-Auswertung und Rohdaten.
              </p>
              <div className="mt-4 grid gap-4 xl:grid-cols-2">
                {visibleDetailModules.map((item) => {
                  const result = detailResults[item.id];
                  const ok = result?.ok ?? false;
                  const cveFindings = item.id === "cve" ? cveFindingsFromPayload(result?.payload) : [];
                  return (
                    <article
                      key={item.id}
                      className={`rounded-2xl border p-4 ${
                        ok
                          ? "border-emerald-300/30 bg-emerald-500/10 text-emerald-100"
                          : "border-amber-300/30 bg-amber-500/10 text-amber-100"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3">
                        <h3 className="text-sm font-semibold">{item.title}</h3>
                        <span className="rounded-full border border-white/20 px-2 py-0.5 text-[11px]">
                          {detailsLoading ? "laedt" : `Status ${result?.statusCode ?? "--"}`}
                        </span>
                      </div>
                      <p className="mt-2 font-mono text-[11px] opacity-90">
                        {item.method} {item.path}
                      </p>
                      <p className="mt-2 text-xs">{result?.summary ?? "warte auf Daten"}</p>
                      <div className="mt-2 space-y-1 text-xs">
                        {(result?.preview ?? []).slice(0, 4).map((line, index) => (
                          <p key={`${item.id}-preview-${index}`} className="opacity-90">
                            {line}
                          </p>
                        ))}
                      </div>
                      {item.id === "cve" ? (
                        <div className="mt-3 space-y-2">
                          <p className="text-xs font-semibold">Lesbare CVE-Nachrichten</p>
                          {cveFindings.length > 0 ? (
                            <div className="max-h-56 space-y-2 overflow-auto">
                              {cveFindings.slice(0, 25).map((finding, index) => (
                                <div
                                  key={`cve-finding-${index}`}
                                  className="rounded-lg border border-white/15 bg-slate-950/35 px-3 py-2 text-xs text-slate-100"
                                >
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="font-semibold">{finding.package}</span>
                                    <span className={`rounded-full border px-2 py-0.5 text-[10px] ${severityTone(finding.severity)}`}>
                                      {finding.severity}
                                    </span>
                                    <span className="font-mono text-[10px] text-cyan-200">
                                      {finding.cve_id || "ohne CVE-ID"}
                                    </span>
                                  </div>
                                  <p className="mt-1 text-[11px] text-slate-200">{finding.summary}</p>
                                  <p className="mt-1 text-[10px] text-slate-400">
                                    Fix-Version: {finding.fixed_version || "nicht angegeben"}
                                  </p>
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="text-xs text-slate-300">
                              Keine CVE-Findings im Response oder Zugriff aktuell nicht erlaubt.
                            </p>
                          )}
                        </div>
                      ) : null}
                      {result?.raw ? (
                        <details className="mt-3">
                          <summary className="cursor-pointer text-xs font-semibold">Rohdaten anzeigen</summary>
                          <pre className="mt-2 max-h-40 overflow-auto rounded-lg border border-white/20 bg-slate-950/40 p-2 text-[11px] text-slate-200">
                            {result.raw}
                          </pre>
                        </details>
                      ) : null}
                    </article>
                  );
                })}
              </div>
            </section>

            {visibleProbes.map((probe) => {
              const result = results[probe.id];
              const ok = result?.ok ?? false;
              return (
                <section key={probe.id} id={`ops-${probe.id}`} className="glass-card rounded-3xl p-6">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-lg font-semibold">{probe.title}</h3>
                      <p className="mt-1 font-mono text-xs text-slate-400">
                        {probe.method} {probe.path}
                      </p>
                    </div>
                    <span
                      className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                        ok
                          ? "border-emerald-300/40 bg-emerald-500/10 text-emerald-100"
                          : "border-amber-300/40 bg-amber-500/10 text-amber-100"
                      }`}
                    >
                      {result ? (ok ? "Erreichbar" : "Fehler") : "Ausstehend"}
                    </span>
                  </div>
                  <p className="mt-3 text-sm text-slate-300">
                    Status: {result?.statusCode ?? "--"} | Detail: {result?.detail ?? "warte auf Ergebnis"} | Dauer:{" "}
                    {result?.durationMs ?? "--"} ms
                  </p>
                </section>
              );
            })}
          </div>
        </div>
      </div>
    </main>
  );
}
