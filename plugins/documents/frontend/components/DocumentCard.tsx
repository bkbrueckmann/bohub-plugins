"use client";

const formatDate = (value?: string) => {
  if (!value) return "--";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("de-DE", { day: "2-digit", month: "short" });
};

const statusTone = (status?: string) => {
  const normalized = (status ?? "").toLowerCase();
  if (normalized.includes("processing") || normalized.includes("new")) return "status-processing";
  if (normalized.includes("duplicate")) return "status-processing";
  return "status-ready";
};

export type DocumentRecord = {
  document_id: string;
  filename: string;
  source?: string;
  category?: string;
  ocr_text?: string;
  summary?: string;
  workflow_status?: string;
  content_hash?: string;
  finance?: {
    sender?: string | null;
    amount_eur?: number | null;
    iban?: string | null;
    extracted?: boolean;
  };
  duplicates?: string[];
  links?: string[];
  tags?: string[];
  created_at?: string;
  updated_at?: string;
};

type DocumentCardProps = {
  doc: DocumentRecord;
  onSelect: (doc: DocumentRecord) => void;
  onMagicLinks: (doc: DocumentRecord) => void;
};

export default function DocumentCard({ doc, onSelect, onMagicLinks }: DocumentCardProps) {
  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-700/60 bg-slate-900/60 p-4 transition hover:-translate-y-1 hover:border-cyan-400/40">
      <div className="text-xl">📄</div>
      <p className="mt-2 truncate text-sm font-semibold text-slate-100">{doc.filename || doc.document_id}</p>
      <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400">
        <span>{doc.category ?? "--"}</span>
        <span>{formatDate(doc.created_at)}</span>
      </div>
      <span className={`mt-2 inline-flex rounded px-2 py-1 text-[10px] font-semibold uppercase ${statusTone(doc.workflow_status)}`}>
        {doc.workflow_status ?? "ready"}
      </span>
      <div className="mt-3 flex gap-2">
        <button
          className="flex-1 rounded border border-slate-600/60 bg-slate-950/60 px-2 py-1 text-xs text-slate-200"
          onClick={() => onSelect(doc)}
        >
          Ansehen
        </button>
        <button
          className="rounded border border-slate-600/60 bg-slate-950/60 px-2 py-1 text-xs text-slate-200"
          onClick={() => onMagicLinks(doc)}
        >
          🔗
        </button>
      </div>
    </div>
  );
}
