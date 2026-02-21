"use client";

import { useEffect, useMemo, useState } from "react";
import PageHeader from "@/components/PageHeader";
import ModuleSectionNav from "@/components/ModuleSectionNav";
import ModuleDisabledPage from "@/components/ModuleDisabledPage";
import { useUiFeatureVisibility } from "@/lib/featureVisibility";
import { isFeatureVisible } from "@/lib/topNavigation";
import { useUiPreferences } from "@/lib/uiPreferences";
import KnowledgeEntries from "@/components/knowledge/KnowledgeEntries";
import KnowledgeSources from "@/components/knowledge/KnowledgeSources";
import KnowledgeDeviceEditor, { type ManagedDevice } from "@/components/knowledge/KnowledgeDeviceEditor";

type KnowledgeItem = {
  id: string;
  title: string;
  text: string;
  topic: string;
  source: string;
  severity: "info" | "warning" | "critical";
  timestamp?: string;
};

type KnowledgeSource = {
  id: string;
  label: string;
  endpoint: string;
  available: boolean;
  item_count: number;
  download_pending?: number;
  note?: string;
};

type KnowledgePayload = {
  timestamp: string;
  items: KnowledgeItem[];
  problems: KnowledgeItem[];
  topics: Array<{ topic: string; count: number }>;
  sources: KnowledgeSource[];
  inventory?: {
    timestamp: string;
    total_devices: number;
    sources: string[];
  };
};

const knowledgeTabs = [
  { id: "k-top", label: "↑ Nach oben" },
  { id: "k-search", label: "Suche" },
  { id: "k-problems", label: "Wissensquellen" },
  { id: "k-sources", label: "Datenherkunft" },
  { id: "k-inventory", label: "Inventar" },
  { id: "k-editor", label: "Geraete-Editor" },
  { id: "k-items", label: "Wissenseintraege" },
];

const fallbackData: KnowledgePayload = {
  timestamp: "",
  items: [],
  problems: [],
  topics: [],
  sources: [],
};

const emptyDevice: ManagedDevice = {
  id: "",
  name: "",
  type: "iot",
  ip: "",
  mac: "",
  description: "",
  vendor: "",
  model: "",
  serial_number: "",
  purchase_date: "",
  warranty_until: "",
  invoice_document_id: "",
  invoice_query: "",
  docs_links: [],
  active: true,
};

export default function KnowledgePage() {
  const { navigationMode } = useUiPreferences();
  const { visibility } = useUiFeatureVisibility();
  const [data, setData] = useState<KnowledgePayload>(fallbackData);
  const [loading, setLoading] = useState(true);
  const [downloadBusy, setDownloadBusy] = useState(false);
  const [downloadMessage, setDownloadMessage] = useState("");
  const [inventoryBusy, setInventoryBusy] = useState(false);
  const [inventoryMessage, setInventoryMessage] = useState("");
  const [managedDevicesCount, setManagedDevicesCount] = useState(0);
  const [managedDevices, setManagedDevices] = useState<ManagedDevice[]>([]);
  const [editDeviceId, setEditDeviceId] = useState<string | null>(null);
  const [deviceBusy, setDeviceBusy] = useState(false);
  const [deviceMessage, setDeviceMessage] = useState("");
  const [deviceForm, setDeviceForm] = useState<ManagedDevice>(emptyDevice);
  const [search, setSearch] = useState("");
  const [topicFilter, setTopicFilter] = useState("Alle");
  const moduleEnabled = isFeatureVisible(visibility, "module.knowledge");
  const showDocsSources = isFeatureVisible(visibility, "feature.knowledge.docs");
  const showInventory = isFeatureVisible(visibility, "feature.knowledge.inventory");

  const loadData = async () => {
    try {
      const response = await fetch("/api/knowledge/overview", {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok) throw new Error("Knowledge konnte nicht geladen werden");
      const payload = (await response.json()) as KnowledgePayload;
      setData(payload);
    } finally {
      setLoading(false);
    }
  };

  const loadManagedDevices = async () => {
    try {
      const response = await fetch("/api/knowledge/devices", {
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok) return;
      const payload = (await response.json()) as { total?: number; items?: ManagedDevice[] };
      setManagedDevicesCount(Number(payload.total ?? 0));
      setManagedDevices(Array.isArray(payload.items) ? payload.items : []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (!moduleEnabled) return;
    void loadData();
    void loadManagedDevices();
    const interval = setInterval(() => void loadData(), 60000);
    return () => clearInterval(interval);
  }, [moduleEnabled]);

  const triggerDownload = async () => {
    setDownloadBusy(true);
    setDownloadMessage("");
    try {
      const response = await fetch("/api/knowledge/download", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ force: false }),
        signal: AbortSignal.timeout(120000),
      });
      const payload = (await response.json()) as {
        ok?: boolean;
        downloaded?: number;
        skipped?: number;
        failed?: number;
        error?: string;
      };
      if (!response.ok || payload.ok === false) {
        setDownloadMessage(`Download fehlgeschlagen: ${payload.error ?? "Unbekannter Fehler"}`);
      } else {
        setDownloadMessage(
          `Download fertig: neu=${payload.downloaded ?? 0}, uebersprungen=${payload.skipped ?? 0}, fehler=${payload.failed ?? 0}`,
        );
      }
      await loadData();
    } catch (error) {
      const message = error instanceof Error ? error.message : "Download fehlgeschlagen";
      setDownloadMessage(`Download fehlgeschlagen: ${message}`);
    } finally {
      setDownloadBusy(false);
    }
  };

  const refreshInventory = async () => {
    setInventoryBusy(true);
    setInventoryMessage("");
    try {
      const response = await fetch("/api/knowledge/inventory", {
        method: "POST",
        headers: { "content-type": "application/json" },
        signal: AbortSignal.timeout(60000),
      });
      const payload = (await response.json()) as { total_devices?: number; timestamp?: string };
      if (!response.ok) {
        setInventoryMessage("Inventar-Aktualisierung fehlgeschlagen.");
      } else {
        setInventoryMessage(`Inventar aktualisiert: ${payload.total_devices ?? 0} Geraete.`);
      }
      await loadData();
      await loadManagedDevices();
    } catch {
      setInventoryMessage("Inventar-Aktualisierung fehlgeschlagen.");
    } finally {
      setInventoryBusy(false);
    }
  };

  const resetDeviceForm = () => {
    setEditDeviceId(null);
    setDeviceForm(emptyDevice);
  };

  const saveDevice = async () => {
    if (!deviceForm.id.trim() || !deviceForm.name.trim()) {
      setDeviceMessage("ID und Name sind Pflichtfelder.");
      return;
    }
    setDeviceBusy(true);
    setDeviceMessage("");
    try {
      const response = await fetch("/api/knowledge/devices", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          device: { ...deviceForm, docs_links: (deviceForm.docs_links ?? []).filter(Boolean) },
        }),
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => ({}))) as { detail?: string };
        throw new Error(payload.detail ?? "Speichern fehlgeschlagen");
      }
      setDeviceMessage(editDeviceId ? "Geraet aktualisiert." : "Geraet angelegt.");
      await loadManagedDevices();
      await refreshInventory();
      resetDeviceForm();
    } catch (error) {
      setDeviceMessage(error instanceof Error ? error.message : "Speichern fehlgeschlagen");
    } finally {
      setDeviceBusy(false);
    }
  };

  const deleteDevice = async (id: string) => {
    setDeviceBusy(true);
    setDeviceMessage("");
    try {
      const response = await fetch("/api/knowledge/devices", {
        method: "DELETE",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id }),
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => ({}))) as { detail?: string };
        throw new Error(payload.detail ?? "Loeschen fehlgeschlagen");
      }
      setDeviceMessage("Geraet geloescht.");
      await loadManagedDevices();
      await refreshInventory();
      if (editDeviceId === id) resetDeviceForm();
    } catch (error) {
      setDeviceMessage(error instanceof Error ? error.message : "Loeschen fehlgeschlagen");
    } finally {
      setDeviceBusy(false);
    }
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return data.items.filter((item) => {
      const topicMatch = topicFilter === "Alle" || item.topic === topicFilter;
      if (!topicMatch) return false;
      if (!q) return true;
      return (
        item.title.toLowerCase().includes(q) ||
        item.text.toLowerCase().includes(q) ||
        item.topic.toLowerCase().includes(q) ||
        item.source.toLowerCase().includes(q)
      );
    });
  }, [data.items, search, topicFilter]);

  const sectionTabs = useMemo(
    () =>
      knowledgeTabs.filter((item) => {
        if (item.id === "k-sources") return showDocsSources;
        if (item.id === "k-inventory" || item.id === "k-editor") return showInventory;
        return true;
      }),
    [showDocsSources, showInventory],
  );

  const updatedAt = data.timestamp ? new Date(data.timestamp).toLocaleString("de-DE") : "--";

  if (!moduleEnabled) {
    return <ModuleDisabledPage title="Wissensdatenbank" moduleKey="module.knowledge" />;
  }

  return (
    <main id="k-top" className="relative min-h-screen bg-[#0a0b12] text-slate-100">
      <div className="pointer-events-none absolute inset-0">
        <div className="animated-backdrop" />
        <div className="absolute -left-24 top-[-20%] h-[28rem] w-[28rem] rounded-full bg-cyan-400/20 blur-[160px]" />
        <div className="absolute right-[-10%] top-8 h-[30rem] w-[30rem] rounded-full bg-pink-500/20 blur-[180px]" />
        <div className="absolute bottom-[-30%] left-[30%] h-[36rem] w-[36rem] rounded-full bg-amber-300/20 blur-[200px]" />
      </div>

      <div className="relative mx-auto flex max-w-7xl flex-col gap-6 px-6 py-10">
        <PageHeader
          title="Wissensdatenbank"
          subtitle="Volltextsuche, Themen, Datenherkunft und aktuelle Probleme aus Live-/DSM-Daten."
          breadcrumbs={[{ label: "Wissensdatenbank" }]}
          actions={
            <div className="rounded-full border border-emerald-300/40 bg-emerald-500/10 px-4 py-2 text-sm text-emerald-200">
              Sync: {updatedAt}
            </div>
          }
        />

        <div className={navigationMode === "top" ? "space-y-6" : "grid gap-6 lg:grid-cols-[260px_1fr]"}>
          <ModuleSectionNav
            items={sectionTabs}
            mode={navigationMode}
            title="Knowledge Control Center"
            quickLinks={[
              { label: "Frontpage", href: "/" },
              { label: "Einstellungen", href: "/settings?tab=documents" },
              { label: "Knowledge", href: "/knowledge" },
              { label: "DSM", href: "/dsm" },
            ]}
            isLoading={loading}
            loadingTitle="Wissensdatenbank wird geladen..."
            loadingDetail="Themen, API-Wissen und Problemhinweise werden zusammengefuehrt."
          />

          <div className="space-y-6">
            {/* 1. Suche */}
            <KnowledgeEntries
              mode="search"
              items={filtered}
              search={search}
              topicFilter={topicFilter}
              topics={data.topics}
              onSearch={setSearch}
              onTopicFilter={setTopicFilter}
            />

            {/* 2. Wissensquellen + Datenherkunft */}
            {showDocsSources ? (
              <KnowledgeSources
                problems={data.problems}
                sources={data.sources}
                downloadBusy={downloadBusy}
                downloadMessage={downloadMessage}
                inventoryBusy={inventoryBusy}
                inventoryMessage={inventoryMessage}
                onDownload={() => void triggerDownload()}
                onRefreshInventory={() => void refreshInventory()}
              />
            ) : (
              <section id="k-problems" className="glass-card rounded-3xl p-6">
                <h2 className="text-lg font-semibold">Wissensquellen</h2>
                <div className="mt-3 grid gap-2">
                  {data.problems.length > 0 ? (
                    data.problems.slice(0, 20).map((item) => (
                      <div
                        key={`problem-${item.id}`}
                        className={`rounded-xl border px-3 py-2 text-sm ${
                          item.severity === "critical"
                            ? "border-red-400/30 bg-red-500/10 text-red-200"
                            : item.severity === "warning"
                              ? "border-amber-400/30 bg-amber-500/10 text-amber-200"
                              : "border-slate-700/60 bg-slate-900/50 text-slate-100"
                        }`}
                      >
                        <p className="font-semibold">{item.title}</p>
                        <p className="mt-1 text-xs opacity-90">{item.text}</p>
                        <p className="mt-1 text-[11px] uppercase tracking-[0.2em] opacity-70">
                          {item.topic} | {item.source}
                        </p>
                      </div>
                    ))
                  ) : (
                    <p className="text-sm text-slate-400">Keine aktuellen Problemhinweise gefunden.</p>
                  )}
                </div>
              </section>
            )}

            {/* 3. Inventar */}
            {showInventory ? (
              <section id="k-inventory" className="glass-card rounded-3xl p-6">
                <h2 className="text-lg font-semibold">Heimnetz Inventar</h2>
                <p className="mt-1 text-xs text-slate-400">
                  Letzter Scan: {data.inventory?.timestamp ? new Date(data.inventory.timestamp).toLocaleString("de-DE") : "--"} |
                  Geraete: {data.inventory?.total_devices ?? 0}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  Quellen: {(data.inventory?.sources ?? []).join(", ") || "--"}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  Manuell gepflegte Geraete: {managedDevicesCount}
                </p>
              </section>
            ) : null}

            {/* 4. Geraete-Editor */}
            {showInventory ? (
              <KnowledgeDeviceEditor
                form={deviceForm}
                editDeviceId={editDeviceId}
                deviceMessage={deviceMessage}
                deviceBusy={deviceBusy}
                managedDevices={managedDevices}
                onFormChange={(f) => setDeviceForm((prev) => ({ ...prev, ...f }))}
                onNew={resetDeviceForm}
                onSave={() => void saveDevice()}
                onDelete={(id) => void deleteDevice(id)}
                onEdit={(device) => {
                  setEditDeviceId(device.id);
                  setDeviceForm({ ...device, docs_links: device.docs_links ?? [] });
                }}
              />
            ) : null}

            {/* 5. Wissenseintraege (am Ende) */}
            <KnowledgeEntries
              mode="items"
              items={filtered}
              search={search}
              topicFilter={topicFilter}
              topics={data.topics}
              onSearch={setSearch}
              onTopicFilter={setTopicFilter}
            />
          </div>
        </div>
      </div>
    </main>
  );
}
