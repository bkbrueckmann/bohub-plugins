"use client";

import type { DocumentRecord } from "./DocumentCard";

type ChatMessage = { role: "system" | "user" | "assistant"; text: string };

type DeviceLink = {
  device_id?: string;
  name?: string;
  type?: string;
};

type ExpiryResponse = {
  total?: number;
  items?: Array<Record<string, unknown>>;
};

type PrivacyResponse = {
  flagged?: boolean;
  redactions?: Array<Record<string, unknown>>;
};

type DocInsights = {
  total_documents?: number;
  status_breakdown?: Record<string, number>;
  sender_breakdown?: Record<string, number>;
  duplicates_count?: number;
  linked_documents?: number;
  average_amount_eur?: number;
};

type DocumentChatPanelProps = {
  selectedDoc: DocumentRecord | null;
  docLinks: string[];
  docDevices: DeviceLink[];
  docVersions: Array<Record<string, unknown>>;
  expiryResult: ExpiryResponse | null;
  privacyResult: PrivacyResponse | null;
  detailMessage: string;
  chatMessages: ChatMessage[];
  chatInput: string;
  chatBusy: boolean;
  chatTab: "chat" | "insights" | "magiclinks";
  insights: DocInsights | null;
  insightsTotal: number;
  onTabChange: (tab: "chat" | "insights" | "magiclinks") => void;
  onChatInputChange: (v: string) => void;
  onSend: () => void;
  onCreateVersion: (doc: DocumentRecord) => void;
  onRunExpiry: (doc: DocumentRecord) => void;
  onRunPrivacy: (doc: DocumentRecord) => void;
  onReloadDetails: (doc: DocumentRecord) => void;
};

export default function DocumentChatPanel({
  selectedDoc,
  docLinks,
  docDevices,
  docVersions,
  expiryResult,
  privacyResult,
  detailMessage,
  chatMessages,
  chatInput,
  chatBusy,
  chatTab,
  insights,
  insightsTotal,
  onTabChange,
  onChatInputChange,
  onSend,
  onCreateVersion,
  onRunExpiry,
  onRunPrivacy,
  onReloadDetails,
}: DocumentChatPanelProps) {
  return (
    <div className="flex flex-col gap-6">
      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-5">
        <div className="mb-4">
          <h2 className="text-lg font-semibold text-slate-100">Chat mit Dokumenten</h2>
          <p className="text-xs text-slate-400">Stelle Fragen zu deinen hochgeladenen Dokumenten.</p>
        </div>
        <div className="mb-4 flex gap-6 border-b border-slate-700/60 pb-2 text-xs uppercase tracking-[0.2em] text-slate-400">
          <button className={chatTab === "chat" ? "text-cyan-300" : ""} onClick={() => onTabChange("chat")}>
            Chat
          </button>
          <button className={chatTab === "insights" ? "text-cyan-300" : ""} onClick={() => onTabChange("insights")}>
            Insights
          </button>
          <button className={chatTab === "magiclinks" ? "text-cyan-300" : ""} onClick={() => onTabChange("magiclinks")}>
            Magic Links
          </button>
        </div>

        {chatTab === "chat" ? (
          <div className="flex h-[420px] flex-col">
            <div className="flex-1 space-y-3 overflow-y-auto pr-1 text-sm">
              {chatMessages.map((msg, idx) => (
                <div
                  key={`${msg.role}-${idx}`}
                  className={`rounded-lg border px-3 py-2 text-xs ${
                    msg.role === "user"
                      ? "ml-auto max-w-[85%] border-cyan-300/30 bg-cyan-500/10 text-slate-100"
                      : msg.role === "assistant"
                        ? "border-violet-300/30 bg-violet-500/10 text-slate-100"
                        : "border-slate-700/60 bg-slate-950/50 text-slate-300"
                  }`}
                >
                  {msg.text}
                </div>
              ))}
            </div>
            <div className="mt-4 flex gap-2">
              <textarea
                value={chatInput}
                onChange={(e) => onChatInputChange(e.target.value)}
                placeholder="Frag mich etwas ueber deine Dokumente..."
                className="min-h-[60px] flex-1 rounded-lg border border-slate-700/60 bg-slate-950/70 px-3 py-2 text-xs text-slate-100"
              />
              <button
                disabled={chatBusy}
                onClick={onSend}
                className="rounded-lg bg-gradient-to-r from-cyan-500 to-blue-500 px-4 py-2 text-xs font-semibold text-white"
              >
                {chatBusy ? "..." : "Senden"}
              </button>
            </div>
          </div>
        ) : null}

        {chatTab === "insights" ? (
          <div className="space-y-3 text-xs text-slate-300">
            <p>Total Dokumente: {insightsTotal}</p>
            <p>Linked Dokumente: {insights?.linked_documents ?? 0}</p>
            <p>Durchschnitt Betrag: {insights?.average_amount_eur ?? 0} EUR</p>
            <div className="rounded-lg border border-slate-700/60 bg-slate-950/40 p-3">
              <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500">Status Breakdown</p>
              <pre className="mt-2 text-[11px] text-slate-300">
                {JSON.stringify(insights?.status_breakdown ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        ) : null}

        {chatTab === "magiclinks" ? (
          <div className="space-y-3 text-xs text-slate-300">
            <p className="text-slate-400">Verknuepfte Geraete zum ausgewaehlten Dokument.</p>
            {selectedDoc ? (
              <>
                <p className="text-xs text-slate-400">Dokument: {selectedDoc.filename || selectedDoc.document_id}</p>
                <div className="space-y-2">
                  {docDevices.length === 0 ? (
                    <p className="text-xs text-slate-500">Keine Links vorhanden.</p>
                  ) : (
                    docDevices.map((item, idx) => (
                      <div key={`${item.device_id ?? "device"}-${idx}`} className="rounded-lg border border-slate-700/60 bg-slate-950/40 px-3 py-2">
                        <p className="text-sm font-semibold">{item.name ?? item.device_id}</p>
                        <p className="text-[11px] text-slate-400">Typ: {item.type ?? "--"}</p>
                      </div>
                    ))
                  )}
                </div>
              </>
            ) : (
              <p className="text-xs text-slate-500">Bitte ein Dokument auswaehlen.</p>
            )}
          </div>
        ) : null}
      </div>

      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-5">
        <h3 className="text-sm font-semibold text-slate-100">Dokument Details</h3>
        {selectedDoc ? (
          <div className="mt-3 space-y-3 text-xs text-slate-300">
            <div className="rounded-lg border border-slate-700/60 bg-slate-950/40 p-3">
              <p className="text-sm font-semibold text-slate-100">{selectedDoc.filename}</p>
              <p className="text-[11px] text-slate-500">ID: {selectedDoc.document_id}</p>
              <p className="mt-1 text-[11px] text-slate-400">Kategorie: {selectedDoc.category ?? "--"} | Quelle: {selectedDoc.source ?? "--"}</p>
              <p className="mt-1 text-[11px] text-slate-400">Status: {selectedDoc.workflow_status ?? "--"}</p>
            </div>

            <div className="grid gap-2 md:grid-cols-2">
              <button
                onClick={() => onCreateVersion(selectedDoc)}
                className="rounded-lg border border-cyan-300/40 bg-cyan-500/10 px-3 py-2 text-xs text-cyan-100"
              >
                Version speichern
              </button>
              <button
                onClick={() => onRunExpiry(selectedDoc)}
                className="rounded-lg border border-amber-300/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-100"
              >
                Ablaufdaten lesen
              </button>
              <button
                onClick={() => onRunPrivacy(selectedDoc)}
                className="rounded-lg border border-violet-300/40 bg-violet-500/10 px-3 py-2 text-xs text-violet-100"
              >
                Privacy Scan
              </button>
              <button
                onClick={() => onReloadDetails(selectedDoc)}
                className="rounded-lg border border-slate-600/60 bg-slate-900/60 px-3 py-2 text-xs text-slate-200"
              >
                Details neu laden
              </button>
            </div>

            {detailMessage ? <p className="text-xs text-slate-400">{detailMessage}</p> : null}

            <div className="rounded-lg border border-slate-700/60 bg-slate-950/40 p-3">
              <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500">Links</p>
              {docLinks.length === 0 ? (
                <p className="text-xs text-slate-500">Keine Links.</p>
              ) : (
                <div className="mt-2 flex flex-wrap gap-2">
                  {docLinks.map((link) => (
                    <span key={link} className="rounded border border-cyan-400/30 bg-cyan-500/10 px-2 py-1 text-[10px] text-cyan-100">
                      {link}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-lg border border-slate-700/60 bg-slate-950/40 p-3">
              <p className="text-[10px] uppercase tracking-[0.2em] text-slate-500">Versions</p>
              {docVersions.length === 0 ? (
                <p className="text-xs text-slate-500">Keine Versionen.</p>
              ) : (
                <div className="mt-2 max-h-40 space-y-2 overflow-y-auto">
                  {docVersions.map((version, idx) => (
                    <pre key={idx} className="rounded bg-slate-900/60 p-2 text-[11px] text-slate-300">
                      {JSON.stringify(version, null, 2)}
                    </pre>
                  ))}
                </div>
              )}
            </div>

            {expiryResult ? (
              <div className="rounded-lg border border-amber-300/30 bg-amber-500/10 p-3 text-xs text-amber-100">
                <p className="text-[10px] uppercase tracking-[0.2em] text-amber-200">Ablaufdaten</p>
                <p className="mt-1">Treffer: {expiryResult.total ?? 0}</p>
                <pre className="mt-2 text-[11px] text-amber-100">
                  {JSON.stringify(expiryResult.items ?? [], null, 2)}
                </pre>
              </div>
            ) : null}

            {privacyResult ? (
              <div className="rounded-lg border border-violet-300/30 bg-violet-500/10 p-3 text-xs text-violet-100">
                <p className="text-[10px] uppercase tracking-[0.2em] text-violet-200">Privacy Scan</p>
                <p className="mt-1">Flagged: {privacyResult.flagged ? "ja" : "nein"}</p>
                <pre className="mt-2 text-[11px] text-violet-100">
                  {JSON.stringify(privacyResult.redactions ?? [], null, 2)}
                </pre>
              </div>
            ) : null}
          </div>
        ) : (
          <p className="mt-3 text-xs text-slate-500">Waehle links ein Dokument aus.</p>
        )}
      </div>
    </div>
  );
}
