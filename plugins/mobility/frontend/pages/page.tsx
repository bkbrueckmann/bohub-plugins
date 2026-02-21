"use client";

import { useEffect, useMemo, useState } from "react";
import PageHeader from "@/components/PageHeader";
import ModuleSectionNav from "@/components/ModuleSectionNav";
import ModuleDisabledPage from "@/components/ModuleDisabledPage";
import { useUiFeatureVisibility } from "@/lib/featureVisibility";
import { isFeatureVisible } from "@/lib/topNavigation";
import { useUiPreferences } from "@/lib/uiPreferences";

type MobilityBoardRow = {
  id: string;
  line: string;
  direction: string;
  whenLabel: string;
  delayMinutes: number;
};

type MobilityBoard = {
  title: string;
  subtitle: string;
  query: string;
  rows: MobilityBoardRow[];
  loading: boolean;
  error: string;
};

type TankStation = {
  id: string;
  brand: string;
  street: string;
  houseNumber: string;
  price: number;
  isOpen: boolean;
};

const SECTION_ITEMS = [
  { id: "page-top", label: "↑ Nach oben" },
  { id: "a-state", label: "1. Mobility State" },
  { id: "b-waze", label: "2. Waze Live Map" },
  { id: "c-departures", label: "3. OePNV Abfahrten" },
  { id: "d-fuel", label: "4. Tank-Vergleich" },
];

const QUICK_LINKS = [
  { label: "Frontpage", href: "/" },
  { label: "Einstellungen", href: "/settings" },
  { label: "Mobility", href: "/mobility" },
  { label: "Standort", href: "/location" },
];

const WAZE_URL = "https://embed.waze.com/iframe?zoom=13&lat=51.340&lon=7.042&ct=livemap";

const INITIAL_BOARDS: MobilityBoard[] = [
  {
    title: "Velbert Am Berg",
    subtitle: "Heiligenhauser Str. / Jahnstr.",
    query: "Velbert Am Berg",
    rows: [],
    loading: true,
    error: "",
  },
  {
    title: "Hardenberger Strasse",
    subtitle: "Alternative (ca. 400m)",
    query: "Velbert Hardenberger Strasse",
    rows: [],
    loading: true,
    error: "",
  },
];

async function loadBoard(board: MobilityBoard): Promise<MobilityBoard> {
  try {
    const response = await fetch(
      `/api/backend/api/mobility/departures?query=${encodeURIComponent(board.query)}&results=6&duration=60`,
      {
        cache: "no-store",
        signal: AbortSignal.timeout(12000),
      }
    );
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const payload = (await response.json()) as { detail?: string };
        if (payload.detail) detail = payload.detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }

    const depData = (await response.json()) as {
      stopId?: string | null;
      departures?: Array<{
        tripId?: string;
        when?: string | null;
        plannedWhen?: string | null;
        delay?: number | null;
        line?: { name?: string | null };
        direction?: string | null;
      }>;
    };

    if (!depData.stopId) {
      return { ...board, loading: false, rows: [], error: "Haltestelle nicht gefunden." };
    }

    const rows = (depData.departures ?? []).map((item, index) => {
      const when = item.when ?? item.plannedWhen;
      const dt = when ? new Date(when) : null;
      const whenLabel = dt
        ? dt.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })
        : "--:--";
      return {
        id: item.tripId ?? `${board.query}-${index}-${whenLabel}`,
        line: item.line?.name?.trim() || "--",
        direction: item.direction?.trim() || "Unbekannt",
        whenLabel,
        delayMinutes: Math.max(0, Math.round((item.delay ?? 0) / 60)),
      } satisfies MobilityBoardRow;
    });

    return {
      ...board,
      rows,
      loading: false,
      error: rows.length === 0 ? "Keine Abfahrten in den naechsten 60 Minuten." : "",
    };
  } catch (err) {
    return {
      ...board,
      loading: false,
      rows: [],
      error: err instanceof Error ? err.message : "Fehler beim Laden der Abfahrten.",
    };
  }
}

export default function MobilityPage() {
  const { navigationMode } = useUiPreferences();
  const { visibility } = useUiFeatureVisibility();
  const [integration, setIntegration] = useState<Record<string, unknown> | null>(null);
  const [integrationError, setIntegrationError] = useState("");
  const [boards, setBoards] = useState<MobilityBoard[]>(INITIAL_BOARDS);
  const [fuelStations, setFuelStations] = useState<TankStation[]>([]);
  const [fuelLoading, setFuelLoading] = useState(true);
  const [fuelError, setFuelError] = useState("");

  const moduleEnabled = isFeatureVisible(visibility, "module.mobility");

  const loading = useMemo(() => boards.some((board) => board.loading) || fuelLoading, [boards, fuelLoading]);

  useEffect(() => {
    if (!moduleEnabled) return;

    let active = true;

    const loadIntegration = async () => {
      try {
        const response = await fetch("/api/backend/api/mobility/integration", {
          cache: "no-store",
          signal: AbortSignal.timeout(12000),
        });
        if (!response.ok) throw new Error(`Mobility Integration HTTP ${response.status}`);
        const payload = (await response.json()) as Record<string, unknown>;
        if (!active) return;
        setIntegration(payload);
        setIntegrationError("");
      } catch (err) {
        if (!active) return;
        setIntegration(null);
        setIntegrationError(err instanceof Error ? err.message : "Integration nicht erreichbar.");
      }
    };

    const loadDepartures = async () => {
      setBoards((prev) => prev.map((board) => ({ ...board, loading: true })));
      const loaded = await Promise.all(boards.map((board) => loadBoard(board)));
      if (!active) return;
      setBoards(loaded);
    };

    const loadFuel = async () => {
      setFuelLoading(true);
      try {
        const response = await fetch("/api/backend/mobility/fuel?lat=51.331&lng=7.015&rad=3&sort=price&type=e10", {
          cache: "no-store",
          signal: AbortSignal.timeout(12000),
        });
        if (!response.ok) {
          let detail = `Tank API HTTP ${response.status}`;
          try {
            const payload = (await response.json()) as { detail?: string };
            if (payload.detail) detail = payload.detail;
          } catch {
            // ignore
          }
          throw new Error(detail);
        }

        const payload = (await response.json()) as {
          stations?: Array<{
            id?: string;
            brand?: string;
            street?: string;
            houseNumber?: string;
            price?: number;
            isOpen?: boolean;
          }>;
        };

        const stations = (payload.stations ?? [])
          .filter((station) => {
            const brand = (station.brand ?? "").toUpperCase();
            const street = (station.street ?? "").toLowerCase();
            const isHem =
              brand.includes("HEM") && (street.includes("heiligenhauser") || street.includes("heiligenhauser str"));
            const isJet = brand.includes("JET") && street.includes("pinner");
            return isHem || isJet;
          })
          .map((station, index) => ({
            id: station.id ?? `station-${index}`,
            brand: station.brand ?? "Unbekannt",
            street: station.street ?? "",
            houseNumber: station.houseNumber ?? "",
            price: Number(station.price ?? 0),
            isOpen: Boolean(station.isOpen),
          }))
          .sort((a, b) => a.price - b.price);

        if (!active) return;
        setFuelStations(stations);
        setFuelError(stations.length === 0 ? "Keine passenden Stationen gefunden." : "");
      } catch (err) {
        if (!active) return;
        setFuelStations([]);
        setFuelError(err instanceof Error ? err.message : "Ladefehler bei Tankpreisen.");
      } finally {
        if (active) setFuelLoading(false);
      }
    };

    void loadIntegration();
    void loadDepartures();
    void loadFuel();

    const departuresInterval = setInterval(() => void loadDepartures(), 60000);
    const fuelInterval = setInterval(() => void loadFuel(), 300000);
    return () => {
      active = false;
      clearInterval(departuresInterval);
      clearInterval(fuelInterval);
    };
  }, [moduleEnabled]);

  if (!moduleEnabled) {
    return <ModuleDisabledPage title="Mobility Live Monitor" moduleKey="module.mobility" />;
  }

  return (
    <main id="page-top" className="relative min-h-screen bg-[#0a0b12] text-slate-100">
      <div className="pointer-events-none absolute inset-0">
        <div className="animated-backdrop" />
      </div>
      <div className="relative mx-auto max-w-7xl px-6 py-10">
        <PageHeader
          title="Mobility Live Monitor"
          subtitle="Waze Map, OePNV-Abfahrten und Tank-Vergleich fuer Velbert"
          breadcrumbs={[{ label: "Mobility Live Monitor" }]}
          />

        <div className={navigationMode === "top" ? "space-y-6" : "grid gap-6 lg:grid-cols-[260px_1fr]"}>
          <ModuleSectionNav
            items={SECTION_ITEMS}
            mode={navigationMode}
            quickLinks={QUICK_LINKS}
            isLoading={loading}
            loadingTitle="Lade Mobility-Daten..."
            loadingDetail="Map, Abfahrten und Tankpreise werden aktualisiert."
          />

          <div className="space-y-6">
            <section id="a-state" className="glass-card scroll-mt-20 rounded-3xl p-6">
              <h2 className="text-lg font-semibold">1. Mobility State</h2>
              {integrationError ? (
                <div className="mt-4 rounded-xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
                  {integrationError}
                </div>
              ) : null}
              <pre className="mt-3 max-h-[22rem] overflow-auto text-xs text-slate-300">{JSON.stringify(integration, null, 2)}</pre>
            </section>

            <section id="b-waze" className="glass-card scroll-mt-20 rounded-3xl p-6">
              <h2 className="text-lg font-semibold">2. Waze Live Map</h2>
              <p className="mt-2 text-sm text-slate-400">Live-Verkehr rund um Velbert, eingebettet als große Karte.</p>
              <div className="mt-4 overflow-hidden rounded-2xl border border-slate-700/60 bg-slate-900/40">
                <iframe title="Waze Velbert" src={WAZE_URL} loading="lazy" className="h-[560px] w-full" allowFullScreen />
              </div>
            </section>

            <section id="c-departures" className="glass-card scroll-mt-20 rounded-3xl p-6">
              <h2 className="text-lg font-semibold">3. OePNV Abfahrten</h2>
              <div className="mt-4 grid gap-4 lg:grid-cols-2">
                {boards.map((board) => (
                  <article key={board.query} className="rounded-2xl border border-slate-700/60 bg-slate-900/40 p-4">
                    <p className="text-base font-semibold">{board.title}</p>
                    <p className="mt-1 text-xs text-slate-400">{board.subtitle}</p>
                    {board.loading ? <p className="mt-4 text-sm text-slate-400">Lade Abfahrten...</p> : null}
                    {board.error && !board.loading ? (
                      <p className="mt-4 rounded-lg border border-amber-400/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
                        {board.error}
                      </p>
                    ) : null}
                    {!board.loading && !board.error ? (
                      <div className="mt-4 space-y-2">
                        {board.rows.map((row) => (
                          <div
                            key={row.id}
                            className="flex items-start justify-between gap-3 rounded-lg border border-slate-700/50 bg-slate-950/40 px-3 py-2"
                          >
                            <div className="min-w-0">
                              <span className="inline-block min-w-10 rounded bg-slate-700 px-2 py-0.5 text-center text-xs font-semibold text-white">
                                {row.line}
                              </span>
                              <p className="mt-1 truncate text-sm text-slate-200">{row.direction}</p>
                            </div>
                            <div className="shrink-0 text-right">
                              <p className="text-sm font-semibold text-rose-200">{row.whenLabel}</p>
                              {row.delayMinutes > 0 ? (
                                <p className="text-xs text-rose-300">+{row.delayMinutes} min</p>
                              ) : (
                                <p className="text-xs text-emerald-300">planmaessig</p>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </article>
                ))}
              </div>
            </section>

            <section id="d-fuel" className="glass-card scroll-mt-20 rounded-3xl p-6">
              <h2 className="text-lg font-semibold">4. Tank-Vergleich</h2>
              <p className="mt-2 text-sm text-slate-400">Datenquelle: Tankerkoenig, Radius 3 km, Typ E10.</p>
              {fuelError ? (
                <div className="mt-4 rounded-xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
                  {fuelError}
                </div>
              ) : null}
              <div className="mt-4 space-y-3">
                {fuelLoading ? <p className="text-sm text-slate-400">Lade Preise...</p> : null}
                {!fuelLoading && fuelStations.length > 0
                  ? fuelStations.map((station, index) => (
                      <div
                        key={station.id}
                        className="flex items-center justify-between rounded-xl border border-slate-700/60 bg-slate-900/40 px-4 py-3"
                      >
                        <div>
                          <p className="text-base font-semibold text-slate-100">{station.brand}</p>
                          <p className="text-xs text-slate-400">
                            {station.street} {station.houseNumber}
                          </p>
                          <p className={`mt-1 text-xs ${station.isOpen ? "text-emerald-300" : "text-rose-300"}`}>
                            {station.isOpen ? "Geoeffnet" : "Geschlossen"}
                          </p>
                        </div>
                        <div className="text-right">
                          <p className={`text-2xl font-semibold ${index === 0 ? "text-emerald-300" : "text-slate-100"}`}>
                            {station.price.toFixed(2)} EUR
                          </p>
                        </div>
                      </div>
                    ))
                  : null}
              </div>
            </section>
          </div>
        </div>
      </div>
    </main>
  );
}
