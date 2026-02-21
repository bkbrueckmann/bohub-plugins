"use client";

import DocumentCard, { type DocumentRecord } from "./DocumentCard";

export type SearchFilters = {
  status: string;
  category: string;
  sender: string;
  min_amount: string;
  max_amount: string;
  has_iban: boolean;
};

type DocumentGridProps = {
  documents: DocumentRecord[];
  docLoading: boolean;
  search: string;
  filters: SearchFilters;
  showFilters: boolean;
  insightsTotal: number;
  processingCount: number;
  duplicateCount: number;
  onSearch: (v: string) => void;
  onFilterChange: (f: Partial<SearchFilters>) => void;
  onToggleFilters: () => void;
  onUploadOpen: () => void;
  onFilePickerClick: () => void;
  onSelect: (doc: DocumentRecord) => void;
  onMagicLinks: (doc: DocumentRecord) => void;
};

export default function DocumentGrid({
  documents,
  docLoading,
  search,
  filters,
  showFilters,
  insightsTotal,
  processingCount,
  duplicateCount,
  onSearch,
  onFilterChange,
  onToggleFilters,
  onUploadOpen,
  onFilePickerClick,
  onSelect,
  onMagicLinks,
}: DocumentGridProps) {
  return (
    <>
      <div className="mb-6 flex flex-wrap gap-3">
        <button
          onClick={onUploadOpen}
          className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-500 px-4 py-2 text-xs font-semibold text-white"
        >
          Hochladen
        </button>
        <input
          value={search}
          onChange={(e) => onSearch(e.target.value)}
          placeholder="Dokumente durchsuchen..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-700/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
        />
        <button
          onClick={onToggleFilters}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-600/60 bg-slate-900/60 px-4 py-2 text-xs text-slate-200"
        >
          Filter
        </button>
      </div>

      {showFilters ? (
        <div className="mb-6 grid gap-3 rounded-2xl border border-slate-700/60 bg-slate-900/40 p-4 md:grid-cols-2">
          <input
            value={filters.sender}
            onChange={(e) => onFilterChange({ sender: e.target.value })}
            placeholder="Sender"
            className="rounded-lg border border-slate-700/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
          <input
            value={filters.category}
            onChange={(e) => onFilterChange({ category: e.target.value })}
            placeholder="Kategorie"
            className="rounded-lg border border-slate-700/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
          <input
            value={filters.status}
            onChange={(e) => onFilterChange({ status: e.target.value })}
            placeholder="Status"
            className="rounded-lg border border-slate-700/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
          <input
            value={filters.min_amount}
            onChange={(e) => onFilterChange({ min_amount: e.target.value })}
            placeholder="Min Betrag"
            className="rounded-lg border border-slate-700/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
          <input
            value={filters.max_amount}
            onChange={(e) => onFilterChange({ max_amount: e.target.value })}
            placeholder="Max Betrag"
            className="rounded-lg border border-slate-700/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={filters.has_iban}
              onChange={(e) => onFilterChange({ has_iban: e.target.checked })}
            />
            Hat IBAN
          </label>
        </div>
      ) : null}

      <div
        onClick={onFilePickerClick}
        className="mb-6 cursor-pointer rounded-2xl border-2 border-dashed border-cyan-400/30 bg-cyan-500/10 px-6 py-10 text-center transition hover:border-cyan-400/60 hover:bg-cyan-500/20"
      >
        <p className="text-lg">Dokumente hier ablegen</p>
        <p className="mt-2 text-xs text-cyan-200">oder klicken zum Hochladen</p>
        <p className="mt-2 text-xs text-slate-400">PDF, Bilder, Excel, Word</p>
      </div>

      <div className="mb-6 grid gap-3 md:grid-cols-3">
        <div className="rounded-xl border border-slate-700/60 bg-slate-900/60 px-4 py-3 text-center">
          <p className="text-2xl font-semibold text-cyan-200">{insightsTotal}</p>
          <p className="text-[10px] uppercase tracking-[0.2em] text-slate-400">Dokumente</p>
        </div>
        <div className="rounded-xl border border-slate-700/60 bg-slate-900/60 px-4 py-3 text-center">
          <p className="text-2xl font-semibold text-amber-200">{processingCount}</p>
          <p className="text-[10px] uppercase tracking-[0.2em] text-slate-400">Verarbeitung</p>
        </div>
        <div className="rounded-xl border border-slate-700/60 bg-slate-900/60 px-4 py-3 text-center">
          <p className="text-2xl font-semibold text-violet-200">{duplicateCount}</p>
          <p className="text-[10px] uppercase tracking-[0.2em] text-slate-400">Duplikate</p>
        </div>
      </div>

      <div className="mb-6 flex items-center justify-between">
        <h2 className="text-lg font-semibold">Dokumente</h2>
        <div className="text-xs text-slate-400">{docLoading ? "lade..." : `${documents.length} Eintraege`}</div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        {documents.map((doc) => (
          <DocumentCard
            key={doc.document_id}
            doc={doc}
            onSelect={onSelect}
            onMagicLinks={onMagicLinks}
          />
        ))}
        {!docLoading && documents.length === 0 ? (
          <p className="text-sm text-slate-400">Keine Dokumente gefunden.</p>
        ) : null}
      </div>
    </>
  );
}
