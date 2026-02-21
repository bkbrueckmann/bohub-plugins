"use client";

import { useEffect, useState } from "react";
import PageHeader from "@/components/PageHeader";
import ModuleDisabledPage from "@/components/ModuleDisabledPage";
import { useUiFeatureVisibility } from "@/lib/featureVisibility";
import { isFeatureVisible } from "@/lib/topNavigation";
import PageLayout from "@/components/PageLayout";
import SidePanel from "@/components/SidePanel";
import HealthStatus from "@/components/HealthStatus";
import Link from "next/link";

type PublicIpData = {
  ip?: string;
  org?: string;
  city?: string;
  country_name?: string;
};

export default function NetworkPage() {
  const { visibility } = useUiFeatureVisibility();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [ipData, setIpData] = useState<PublicIpData | null>(null);

  const moduleEnabled = isFeatureVisible(visibility, "module.network");

  const load = async () => {
    try {
      const response = await fetch("/api/backend/api/network/public-ip", {
        cache: "no-store",
        signal: AbortSignal.timeout(12000),
      });
      if (!response.ok) {
        let detail = `Netzwerkstatus HTTP ${response.status}`;
        try {
          const payload = (await response.json()) as { detail?: string };
          if (payload.detail) detail = payload.detail;
        } catch {
          // ignore
        }
        throw new Error(detail);
      }
      setIpData((await response.json()) as PublicIpData);
      setError("");
    } catch (err) {
      setIpData(null);
      setError(err instanceof Error ? err.message : "Netzwerkdaten konnten nicht geladen werden.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!moduleEnabled) return;
    void load();
    const interval = setInterval(() => void load(), 300000);
    return () => clearInterval(interval);
  }, [moduleEnabled]);

  if (!moduleEnabled) {
    return <ModuleDisabledPage title="Network Live Monitor" moduleKey="module.network" />;
  }

  const mainContent = (
    <div className="space-y-6">
        {loading && <p>Lade Netzwerkdaten...</p>}
        {error && <div className="mb-6 rounded-xl border border-red-400/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">{error}</div>}
        
        <section id="a-state" className="glass-card scroll-mt-20 rounded-3xl p-6">
            <h2 className="text-lg font-semibold">1. Network State</h2>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2">
                <p className="text-[11px] uppercase tracking-[0.12em] text-slate-500">IP</p>
                <p className="mt-1 font-mono text-sm text-slate-100">{ipData?.ip ?? "--"}</p>
            </div>
            <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2">
                <p className="text-[11px] uppercase tracking-[0.12em] text-slate-500">Provider</p>
                <p className="mt-1 text-sm text-slate-100">{ipData?.org ?? "--"}</p>
            </div>
            <div className="rounded-xl border border-slate-700/60 bg-slate-900/40 px-3 py-2">
                <p className="text-[11px] uppercase tracking-[0.12em] text-slate-500">Standort</p>
                <p className="mt-1 text-sm text-slate-100">
                {ipData?.city ?? "--"}, {ipData?.country_name ?? "--"}
                </p>
            </div>
            </div>
        </section>

        <section id="b-ip" className="glass-card scroll-mt-20 rounded-3xl p-6">
            <h2 className="text-lg font-semibold">2. Netzwerk Status</h2>
            <div className="mt-4 max-w-md rounded-xl border border-sky-300/40 bg-sky-500/10 p-4">
            <h3 className="text-base font-semibold text-sky-200">Netzwerk Status</h3>
            <div className="mt-3">
                {error ? (
                <p className="text-sm text-amber-200">{error}</p>
                ) : (
                <>
                    <p className="text-xl font-semibold text-slate-100">{ipData?.ip ?? "--"}</p>
                    <p className="mt-1 text-sm text-slate-200">{ipData?.org ?? "--"}</p>
                    <p className="mt-1 text-xs text-slate-300">
                    {ipData?.city ?? "--"}, {ipData?.country_name ?? "--"}
                    </p>
                </>
                )}
            </div>
            <button
                type="button"
                onClick={() => void load()}
                className="mt-4 rounded-lg border border-sky-300/40 bg-sky-500/10 px-3 py-1 text-xs text-sky-100 hover:bg-sky-500/20"
            >
                Neu laden
            </button>
            </div>
        </section>
    </div>
  );

  const sidePanelContent = (
    <SidePanel title="Netzwerk Status">
        <HealthStatus apiCheck="/api/backend/api/network/public-ip" />
        <div className="mt-4">
            <h3 className="text-md font-semibold text-slate-100">Aktionen</h3>
            <div className="mt-2 flex flex-col items-start gap-2">
                <button onClick={() => void load()} className="text-sm text-cyan-400 hover:underline">Daten neu laden</button>
                <Link href="/settings?tab=fritzbox" className="text-sm text-cyan-400 hover:underline">
                    FritzBox Einstellungen
                </Link>
            </div>
        </div>
    </SidePanel>
  );

  return (
    <main id="page-top" className="relative min-h-screen bg-[#0a0b12] text-slate-100">
      <div className="pointer-events-none absolute inset-0">
        <div className="animated-backdrop" />
      </div>
      <div className="relative mx-auto max-w-7xl px-6 py-10">
        <PageHeader
          title="Network Live Monitor"
          subtitle="Public-IP Status und Provider-Information"
          breadcrumbs={[{ label: "Network Live Monitor" }]}
        />
        <PageLayout mainContent={mainContent} sidePanel={sidePanelContent} />
      </div>
    </main>
  );
}
