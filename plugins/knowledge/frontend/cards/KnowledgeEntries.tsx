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

function tone(severity: "info" | "warning" | "critical"): string {
  if (severity === "critical") return "border-red-400/30 bg-red-500/10 text-red-200";
  if (severity === "warning") return "border-amber-400/30 bg-amber-500/10 text-amber-200";
  return "border-slate-700/60 bg-slate-900/50 text-slate-100";
}

type KnowledgeEntriesProps = {
  mode: "search" | "items";
  items: KnowledgeItem[];
  search: string;
  topicFilter: string;
  topics: Array<{ topic: string; count: number }>;
  onSearch: (v: string) => void;
  onTopicFilter: (v: string) => void;
};

export default function KnowledgeEntries({
  mode,
  items,
  search,
  topicFilter,
  topics,
  onSearch,
  onTopicFilter,
}: KnowledgeEntriesProps) {
  if (mode === "search") {
    return (
      <section id="k-search" className="glass-card rounded-3xl p-6">
        <h2 className="text-lg font-semibold">Suche</h2>
        <div className="mt-3 grid gap-3 md:grid-cols-[1fr_auto]">
          <input
            value={search}
            onChange={(e) => onSearch(e.target.value)}
            placeholder="Suche in Titel, Text, Thema oder Herkunft..."
            className="rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-slate-100 outline-none focus:border-cyan-400/40"
          />
          <select
            value={topicFilter}
            onChange={(e) => onTopicFilter(e.target.value)}
            className="rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-slate-100"
          >
            <option value="Alle">Alle Themen</option>
            {topics.map((topic) => (
              <option key={topic.topic} value={topic.topic}>
                {topic.topic} ({topic.count})
              </option>
            ))}
          </select>
        </div>
      </section>
    );
  }

  return (
    <section id="k-items" className="glass-card rounded-3xl p-6">
      <h2 className="text-lg font-semibold">Wissenseintraege</h2>
      <p className="mt-1 text-xs text-slate-400">Gefiltert: {items.length}</p>
      <div className="mt-3 max-h-[900px] space-y-2 overflow-y-auto pr-1">
        {items.length > 0 ? (
          items.map((item) => (
            <article key={item.id} className={`rounded-xl border px-3 py-3 ${tone(item.severity)}`}>
              <p className="font-semibold">{item.title}</p>
              <p className="mt-1 text-sm opacity-90">{item.text}</p>
              <p className="mt-2 text-[11px] uppercase tracking-[0.2em] opacity-70">
                Thema: {item.topic} | Herkunft: {item.source}
              </p>
            </article>
          ))
        ) : (
          <p className="text-sm text-slate-400">Keine Treffer fuer die aktuelle Suche.</p>
        )}
      </div>
    </section>
  );
}
