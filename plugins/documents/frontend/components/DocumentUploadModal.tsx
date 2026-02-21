"use client";

type UploadForm = {
  document_id: string;
  category: string;
  source: string;
  ocr_text: string;
};

type DocumentUploadModalProps = {
  open: boolean;
  busy: boolean;
  message: string;
  form: UploadForm;
  onClose: () => void;
  onFormChange: (f: Partial<UploadForm>) => void;
  onReadFile: () => void;
  onSubmit: () => void;
};

export default function DocumentUploadModal({
  open,
  busy,
  message,
  form,
  onClose,
  onFormChange,
  onReadFile,
  onSubmit,
}: DocumentUploadModalProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 px-4">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-700/60 bg-slate-900/90 p-6">
        <h3 className="text-lg font-semibold text-white">Dokument aufnehmen</h3>
        <p className="mt-1 text-xs text-slate-400">OCR Text und Metadaten fuer das neue Dokument.</p>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          <input
            value={form.document_id}
            onChange={(e) => onFormChange({ document_id: e.target.value })}
            placeholder="Dokument-ID (optional)"
            className="rounded-lg border border-slate-600/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
          <input
            value={form.category}
            onChange={(e) => onFormChange({ category: e.target.value })}
            placeholder="Kategorie"
            className="rounded-lg border border-slate-600/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
          <input
            value={form.source}
            onChange={(e) => onFormChange({ source: e.target.value })}
            placeholder="Quelle"
            className="rounded-lg border border-slate-600/60 bg-slate-950/60 px-3 py-2 text-sm text-slate-100"
          />
        </div>
        <textarea
          value={form.ocr_text}
          onChange={(e) => onFormChange({ ocr_text: e.target.value })}
          placeholder="OCR Text hier einfuegen"
          className="mt-3 min-h-[160px] w-full rounded-lg border border-slate-600/60 bg-slate-950/60 p-3 text-xs text-slate-100"
        />
        {message ? <p className="mt-2 text-xs text-amber-200">{message}</p> : null}
        <div className="mt-4 flex flex-wrap justify-between gap-3">
          <button
            onClick={onClose}
            className="rounded-lg border border-slate-600/60 bg-slate-900/60 px-4 py-2 text-xs text-slate-200"
          >
            Schliessen
          </button>
          <div className="flex gap-2">
            <button
              onClick={onReadFile}
              className="rounded-lg border border-slate-600/60 bg-slate-900/60 px-4 py-2 text-xs text-slate-200"
            >
              Datei lesen
            </button>
            <button
              onClick={onSubmit}
              disabled={busy}
              className="rounded-lg bg-gradient-to-r from-cyan-500 to-blue-500 px-4 py-2 text-xs font-semibold text-white"
            >
              {busy ? "Upload..." : "Aufnehmen"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
