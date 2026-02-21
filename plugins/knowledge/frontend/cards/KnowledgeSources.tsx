"use client";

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

function tone(severity: "info" | "warning" | "critical"): string {
  if (severity === "critical") return "border-red-400/30 bg-red-500/10 text-red-200";
  if (severity === "warning") return "border-amber-400/30 bg-amber-500/10 text-amber-200";
  return "border-slate-700/60 bg-slate-900/50 text-slate-100";
}

type KnowledgeSourcesProps = {
  problems: KnowledgeItem[];
  sources: KnowledgeSource[];
  downloadBusy: boolean;
  downloadMessage: string;
  inventoryBusy: boolean;
  inventoryMessage: string;
  onDownload: () => void;
  onRefreshInventory: () => void;
};

export default function KnowledgeSources({
  problems,
  sources,
  downloadBusy,
  downloadMessage,
  inventoryBusy,
  inventoryMessage,
  onDownload,
  onRefreshInventory,
}: KnowledgeSourcesProps) {
  return (
    <>
      <section id="k-problems" className="glass-card rounded-3xl p-6">
        <h2 className="text-lg font-semibold">Wissensquellen</h2>
        <div className="mt-3 grid gap-2">
          {problems.length > 0 ? (
            problems.slice(0, 20).map((item) => (
              <div key={`problem-${item.id}`} className={`rounded-xl border px-3 py-2 text-sm ${tone(item.severity)}`}>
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

      <section id="k-sources" className="glass-card rounded-3xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Datenherkunft</h2>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={onDownload}
              disabled={downloadBusy}
              className="rounded-xl border border-cyan-300/40 bg-cyan-400/15 px-3 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-cyan-100 transition hover:bg-cyan-400/25 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {downloadBusy ? "Lade..." : "Quellen herunterladen"}
            </button>
            <button
              type="button"
              onClick={onRefreshInventory}
              disabled={inventoryBusy}
              className="rounded-xl border border-emerald-300/40 bg-emerald-500/15 px-3 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-100 transition hover:bg-emerald-400/25 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {inventoryBusy ? "Scan..." : "Inventar aktualisieren"}
            </button>
          </div>
        </div>
        {downloadMessage ? <p className="mt-2 text-xs text-cyan-200">{downloadMessage}</p> : null}
        {inventoryMessage ? <p className="mt-1 text-xs text-emerald-200">{inventoryMessage}</p> : null}
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          {sources.map((source) => (
            <div key={source.id} className="rounded-xl border border-slate-700/60 bg-slate-900/50 px-3 py-2 text-sm">
              <p className="font-semibold text-slate-100">{source.label}</p>
              <p className="mt-1 text-xs text-slate-400">{source.endpoint}</p>
              <p className="mt-1 text-xs text-slate-300">
                Verfuegbar: {source.available ? "ja" : "nein"} | Eintraege: {source.item_count}
              </p>
              {typeof source.download_pending === "number" ? (
                <p className="mt-1 text-xs text-amber-300">Download ausstehend: {source.download_pending}</p>
              ) : null}
              {source.note ? <p className="mt-1 text-xs text-slate-400">{source.note}</p> : null}
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
