"use client";

import { useEffect, useRef, useState } from "react";
import ModuleDisabledPage from "@/components/ModuleDisabledPage";
import HealthStatus from "@/components/HealthStatus";
import { useUiFeatureVisibility } from "@/lib/featureVisibility";
import { isFeatureVisible } from "@/lib/topNavigation";
import DocumentGrid, { type SearchFilters } from "@/components/documents/DocumentGrid";
import DocumentChatPanel from "@/components/documents/DocumentChatPanel";
import DocumentUploadModal from "@/components/documents/DocumentUploadModal";
import type { DocumentRecord } from "@/components/documents/DocumentCard";

const BACKEND_BASE = "/api/backend/api";

type DocInsights = {
  total_documents?: number;
  status_breakdown?: Record<string, number>;
  sender_breakdown?: Record<string, number>;
  duplicates_count?: number;
  linked_documents?: number;
  average_amount_eur?: number;
};

type TimelineEntry = Record<string, unknown>;

type DeviceLink = {
  device_id?: string;
  name?: string;
  type?: string;
};

type DocLinksResponse = {
  document_id?: string;
  links?: string[];
};

type VersionsResponse = {
  total?: number;
  versions?: Array<Record<string, unknown>>;
};

type ExpiryResponse = {
  total?: number;
  items?: Array<Record<string, unknown>>;
};

type PrivacyResponse = {
  flagged?: boolean;
  redactions?: Array<Record<string, unknown>>;
};

type ChatMessage = { role: "system" | "user" | "assistant"; text: string };

const initialFilters: SearchFilters = {
  status: "",
  category: "",
  sender: "",
  min_amount: "",
  max_amount: "",
  has_iban: false,
};

export default function DocumentsLivePage() {
  const { visibility } = useUiFeatureVisibility();
  const moduleEnabled = isFeatureVisible(visibility, "module.documents");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [insights, setInsights] = useState<DocInsights | null>(null);
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [docLoading, setDocLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState<SearchFilters>(initialFilters);
  const [showFilters, setShowFilters] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState<DocumentRecord | null>(null);
  const [docLinks, setDocLinks] = useState<string[]>([]);
  const [docDevices, setDocDevices] = useState<DeviceLink[]>([]);
  const [docVersions, setDocVersions] = useState<Array<Record<string, unknown>>>([]);
  const [expiryResult, setExpiryResult] = useState<ExpiryResponse | null>(null);
  const [privacyResult, setPrivacyResult] = useState<PrivacyResponse | null>(null);
  const [detailMessage, setDetailMessage] = useState("");
  const [chatTab, setChatTab] = useState<"chat" | "insights" | "magiclinks">("chat");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      role: "system",
      text: "Du hast Zugriff auf deine Dokumente. Stell mir Fragen zu Inhalt, Fristen oder Verknuepfungen.",
    },
  ]);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");
  const [uploadForm, setUploadForm] = useState({
    document_id: "",
    category: "Inbox",
    source: "ocr",
    ocr_text: "",
  });

  useEffect(() => {
    if (!moduleEnabled) return;
    const load = async () => {
      try {
        const [i, t] = await Promise.all([
          fetch(`${BACKEND_BASE}/doc-insights/`, { cache: "no-store", signal: AbortSignal.timeout(12000) }),
          fetch(`${BACKEND_BASE}/document-timeline/?limit=50`, { cache: "no-store", signal: AbortSignal.timeout(12000) }),
        ]);
        setInsights(i.ok ? ((await i.json()) as DocInsights) : null);
        const tData = t.ok ? ((await t.json()) as { timeline?: TimelineEntry[] }) : {};
        setTimeline(tData.timeline ?? []);
        setError("");
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Unbekannter Fehler");
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [moduleEnabled]);

  const loadDocuments = async (query: string, nextFilters: SearchFilters) => {
    setDocLoading(true);
    try {
      const hasFilters = Boolean(
        query.trim() ||
          nextFilters.status ||
          nextFilters.category ||
          nextFilters.sender ||
          nextFilters.min_amount ||
          nextFilters.max_amount ||
          nextFilters.has_iban,
      );
      let docs: DocumentRecord[] = [];
      if (hasFilters) {
        const response = await fetch(`${BACKEND_BASE}/documents/search`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            query: query.trim() || undefined,
            status: nextFilters.status || undefined,
            sender: nextFilters.sender || undefined,
            min_amount: nextFilters.min_amount ? Number(nextFilters.min_amount) : undefined,
            max_amount: nextFilters.max_amount ? Number(nextFilters.max_amount) : undefined,
            has_iban: nextFilters.has_iban || undefined,
            category: nextFilters.category || undefined,
          }),
          signal: AbortSignal.timeout(12000),
        });
        const payload = (await response.json().catch(() => ({}))) as { documents?: DocumentRecord[] };
        docs = Array.isArray(payload.documents) ? payload.documents : [];
      } else {
        const response = await fetch(`${BACKEND_BASE}/documents/`, {
          cache: "no-store",
          signal: AbortSignal.timeout(12000),
        });
        const payload = (await response.json().catch(() => ({}))) as { documents?: DocumentRecord[] };
        docs = Array.isArray(payload.documents) ? payload.documents : [];
      }
      setDocuments(docs);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Dokumente konnten nicht geladen werden");
    } finally {
      setDocLoading(false);
    }
  };

  useEffect(() => {
    if (!moduleEnabled) return;
    const handler = setTimeout(() => {
      void loadDocuments(search, filters);
    }, 350);
    return () => clearTimeout(handler);
  }, [search, filters, moduleEnabled]);

  const handleFileSelect = async (file?: File) => {
    if (!file) return;
    try {
      const text = await file.text();
      setUploadForm((prev) => ({
        ...prev,
        document_id: prev.document_id || file.name.replace(/\s+/g, "-").toLowerCase(),
        ocr_text: text,
      }));
      setUploadOpen(true);
    } catch {
      setUploadMessage("Datei konnte nicht gelesen werden. Bitte OCR Text manuell einfuegen.");
      setUploadOpen(true);
    }
  };

  const submitUpload = async () => {
    if (!uploadForm.ocr_text.trim()) {
      setUploadMessage("OCR Text fehlt.");
      return;
    }
    setUploadBusy(true);
    setUploadMessage("");
    try {
      const response = await fetch(`${BACKEND_BASE}/documents/`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          document_id: uploadForm.document_id || undefined,
          category: uploadForm.category || "Inbox",
          source: uploadForm.source || "ocr",
          ocr_text: uploadForm.ocr_text,
        }),
      });
      const payload = (await response.json().catch(() => ({}))) as { document?: DocumentRecord; detail?: string };
      if (!response.ok) throw new Error(payload.detail ?? "Upload fehlgeschlagen");
      setUploadMessage("Dokument aufgenommen.");
      setUploadForm({ document_id: "", category: "Inbox", source: "ocr", ocr_text: "" });
      setUploadOpen(false);
      await loadDocuments(search, filters);
    } catch (err: unknown) {
      setUploadMessage(err instanceof Error ? err.message : "Upload fehlgeschlagen");
    } finally {
      setUploadBusy(false);
    }
  };

  const loadDocDetails = async (doc: DocumentRecord) => {
    setDetailMessage("");
    setDocLinks([]);
    setDocDevices([]);
    setDocVersions([]);
    setExpiryResult(null);
    setPrivacyResult(null);
    try {
      const [linksResp, devicesResp, versionsResp] = await Promise.all([
        fetch(`${BACKEND_BASE}/documents/links/${encodeURIComponent(doc.document_id)}`, {
          cache: "no-store",
          signal: AbortSignal.timeout(8000),
        }),
        fetch(`${BACKEND_BASE}/magic-links/documents/${encodeURIComponent(doc.document_id)}/devices`, {
          cache: "no-store",
          signal: AbortSignal.timeout(8000),
        }).catch(() => null),
        fetch(`${BACKEND_BASE}/personal/documents/${encodeURIComponent(doc.document_id)}/versions`, {
          cache: "no-store",
          signal: AbortSignal.timeout(8000),
        }).catch(() => null),
      ]);
      if (linksResp?.ok) {
        const payload = (await linksResp.json()) as DocLinksResponse;
        setDocLinks(payload.links ?? []);
      }
      if (devicesResp?.ok) {
        const payload = (await devicesResp.json()) as DeviceLink[];
        setDocDevices(Array.isArray(payload) ? payload : []);
      }
      if (versionsResp?.ok) {
        const payload = (await versionsResp.json()) as VersionsResponse;
        setDocVersions(payload.versions ?? []);
      }
    } catch {
      setDetailMessage("Detaildaten konnten nicht geladen werden.");
    }
  };

  const createVersion = async (doc: DocumentRecord) => {
    if (!doc.content_hash) return;
    try {
      const response = await fetch(`${BACKEND_BASE}/personal/documents/${encodeURIComponent(doc.document_id)}/versions`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ content_hash: doc.content_hash }),
      });
      if (response.ok) {
        const payload = (await response.json()) as Record<string, unknown>;
        setDocVersions((prev) => [payload, ...prev]);
        setDetailMessage("Version gespeichert.");
      } else {
        setDetailMessage("Version konnte nicht erstellt werden.");
      }
    } catch {
      setDetailMessage("Version konnte nicht erstellt werden.");
    }
  };

  const runExpiry = async (doc: DocumentRecord) => {
    if (!doc.ocr_text) { setDetailMessage("Kein OCR Text vorhanden."); return; }
    try {
      const response = await fetch(`${BACKEND_BASE}/expiry/extract`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ source_id: doc.document_id, text: doc.ocr_text }),
      });
      const payload = (await response.json()) as ExpiryResponse;
      if (!response.ok) { setDetailMessage("Ablaufdaten konnten nicht extrahiert werden."); return; }
      setExpiryResult(payload);
    } catch {
      setDetailMessage("Ablaufdaten konnten nicht extrahiert werden.");
    }
  };

  const runPrivacy = async (doc: DocumentRecord) => {
    if (!doc.ocr_text) { setDetailMessage("Kein OCR Text vorhanden."); return; }
    try {
      const response = await fetch(`${BACKEND_BASE}/privacy/scan`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ source_id: doc.document_id, text: doc.ocr_text }),
      });
      const payload = (await response.json()) as PrivacyResponse;
      if (!response.ok) { setDetailMessage("Privacy Scan fehlgeschlagen."); return; }
      setPrivacyResult(payload);
    } catch {
      setDetailMessage("Privacy Scan fehlgeschlagen.");
    }
  };

  const sendChat = async () => {
    if (!chatInput.trim()) return;
    const userMessage = chatInput.trim();
    setChatMessages((prev) => [...prev, { role: "user", text: userMessage }]);
    setChatInput("");
    setChatBusy(true);
    try {
      const response = await fetch(`${BACKEND_BASE}/chat/message`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          user_id: "documents-ui",
          message: userMessage,
          context: {
            document_id: selectedDoc?.document_id,
            filename: selectedDoc?.filename,
            summary: selectedDoc?.summary,
          },
        }),
      });
      const payload = (await response.json().catch(() => ({}))) as { response?: string; detail?: string };
      if (!response.ok) throw new Error(payload.detail ?? "Chat fehlgeschlagen");
      setChatMessages((prev) => [...prev, { role: "assistant", text: payload.response ?? "" }]);
    } catch (err: unknown) {
      setChatMessages((prev) => [
        ...prev,
        { role: "assistant", text: err instanceof Error ? err.message : "Chat fehlgeschlagen" },
      ]);
    } finally {
      setChatBusy(false);
    }
  };

  const insightsTotal = insights?.total_documents ?? documents.length;
  const processingCount = insights?.status_breakdown?.processing ?? insights?.status_breakdown?.new ?? 0;
  const duplicateCount = insights?.duplicates_count ?? 0;

  if (!moduleEnabled) {
    return <ModuleDisabledPage title="Dokumentenmanagement" moduleKey="module.documents" />;
  }

  return (
    <main className="relative min-h-screen bg-[#0a0b12] text-slate-100">
      <div className="pointer-events-none absolute inset-0">
        <div className="animated-backdrop" />
      </div>
      <div className="relative mx-auto grid min-h-screen max-w-7xl gap-0 lg:grid-cols-[1.1fr_0.9fr]">
        <section className="border-b border-slate-700/40 px-6 py-10 lg:border-b-0 lg:border-r">
          <div className="mb-8">
            <p className="text-xs uppercase tracking-[0.2em] text-slate-400">Control Room</p>
            <h1 className="mt-2 text-3xl font-semibold text-white">Dokumentenverwaltung</h1>
            <p className="mt-1 text-sm text-slate-300">Verwalte, analysiere und durchsuche all deine Dokumente mit KI.</p>
          </div>

          {error ? (
            <div className="mb-6 rounded-xl border border-red-400/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">
              {error}
            </div>
          ) : null}

          <DocumentGrid
            documents={documents}
            docLoading={docLoading}
            search={search}
            filters={filters}
            showFilters={showFilters}
            insightsTotal={insightsTotal}
            processingCount={processingCount}
            duplicateCount={duplicateCount}
            onSearch={setSearch}
            onFilterChange={(f) => setFilters((prev) => ({ ...prev, ...f }))}
            onToggleFilters={() => setShowFilters((prev) => !prev)}
            onUploadOpen={() => setUploadOpen(true)}
            onFilePickerClick={() => fileInputRef.current?.click()}
            onSelect={(doc) => {
              setSelectedDoc(doc);
              void loadDocDetails(doc);
            }}
            onMagicLinks={(doc) => {
              setSelectedDoc(doc);
              void loadDocDetails(doc);
              setChatTab("magiclinks");
            }}
          />

          {loading ? <p className="mt-4 text-sm text-slate-400">Lade Dokument-Daten...</p> : null}

          <div className="mt-8 rounded-2xl border border-slate-700/60 bg-slate-900/60 p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100">Letzte Aktivitaeten</h3>
              <HealthStatus apiCheck={`${BACKEND_BASE}/doc-insights/`} />
            </div>
            <div className="mt-3 max-h-60 space-y-2 overflow-y-auto pr-1 text-xs">
              {timeline.length === 0 ? (
                <p className="text-slate-400">Keine Timeline-Eintraege.</p>
              ) : (
                timeline.slice(0, 10).map((entry, idx) => (
                  <pre key={idx} className="rounded-lg border border-slate-700/60 bg-slate-950/40 p-2 text-[11px] text-slate-300">
                    {JSON.stringify(entry, null, 2)}
                  </pre>
                ))
              )}
            </div>
          </div>
        </section>

        <section className="px-6 py-10">
          <DocumentChatPanel
            selectedDoc={selectedDoc}
            docLinks={docLinks}
            docDevices={docDevices}
            docVersions={docVersions}
            expiryResult={expiryResult}
            privacyResult={privacyResult}
            detailMessage={detailMessage}
            chatMessages={chatMessages}
            chatInput={chatInput}
            chatBusy={chatBusy}
            chatTab={chatTab}
            insights={insights}
            insightsTotal={insightsTotal}
            onTabChange={setChatTab}
            onChatInputChange={setChatInput}
            onSend={() => void sendChat()}
            onCreateVersion={(doc) => void createVersion(doc)}
            onRunExpiry={(doc) => void runExpiry(doc)}
            onRunPrivacy={(doc) => void runPrivacy(doc)}
            onReloadDetails={(doc) => void loadDocDetails(doc)}
          />
        </section>
      </div>

      <DocumentUploadModal
        open={uploadOpen}
        busy={uploadBusy}
        message={uploadMessage}
        form={uploadForm}
        onClose={() => setUploadOpen(false)}
        onFormChange={(f) => setUploadForm((prev) => ({ ...prev, ...f }))}
        onReadFile={() => void handleFileSelect(fileInputRef.current?.files?.[0])}
        onSubmit={() => void submitUpload()}
      />

      <input
        ref={fileInputRef}
        type="file"
        className="hidden"
        onChange={(e) => void handleFileSelect(e.target.files?.[0])}
      />
    </main>
  );
}
