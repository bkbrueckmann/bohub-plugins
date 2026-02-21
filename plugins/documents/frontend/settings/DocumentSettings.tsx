"use client";

import { useEffect, useState } from "react";
import SettingsField from "@/components/Settings/SettingsField";

type DocumentSettingsData = {
  ocr?: {
    enabled?: boolean;
    language?: string;
    quality_threshold?: number;
  };
  classification?: {
    auto_classify?: boolean;
    confidence_threshold?: number;
    duplicate_detection?: boolean;
  };
  retention?: {
    default_expiry_months?: number;
    auto_archive?: boolean;
    archive_after_months?: number;
    audit_log_days?: number;
    max_doc_size_mb?: number;
  };
  llm?: {
    local_llm_enabled?: boolean;
    ollama_url?: string;
    ollama_model?: string;
  };
  security?: {
    pii_detection?: boolean;
    audit_logging?: boolean;
    double_encryption?: boolean;
  };
};

type Tab = "verarbeitung" | "retention" | "llm" | "sicherheit";

const TABS: { id: Tab; label: string }[] = [
  { id: "verarbeitung", label: "Verarbeitung" },
  { id: "retention", label: "Retention" },
  { id: "llm", label: "LLM Routing" },
  { id: "sicherheit", label: "Sicherheit" },
];

export default function DocumentSettings() {
  const [activeTab, setActiveTab] = useState<Tab>("verarbeitung");
  const [settings, setSettings] = useState<DocumentSettingsData>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void (async () => {
      try {
        const res = await fetch("/api/settings/documents");
        if (res.ok) {
          const data = (await res.json()) as DocumentSettingsData;
          setSettings(data);
        }
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const update = (path: string, value: string | number | boolean) => {
    setSettings((prev: DocumentSettingsData) => {
      const next = structuredClone(prev) as Record<string, unknown>;
      const parts = path.split(".");
      let obj = next;
      for (let i = 0; i < parts.length - 1; i++) {
        if (!obj[parts[i]] || typeof obj[parts[i]] !== "object") {
          obj[parts[i]] = {};
        }
        obj = obj[parts[i]] as Record<string, unknown>;
      }
      obj[parts[parts.length - 1]] = value;
      return next as DocumentSettingsData;
    });
  };

  const reset = (path: string, defaultValue: string | number | boolean) => {
    update(path, defaultValue);
  };

  const save = async () => {
    setSaving(true);
    setMessage("");
    try {
      const res = await fetch("/api/settings/documents", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(settings),
      });
      setMessage(res.ok ? "Gespeichert." : "Fehler beim Speichern.");
    } catch {
      setMessage("Netzwerkfehler.");
    } finally {
      setSaving(false);
      setTimeout(() => setMessage(""), 3000);
    }
  };

  const s = settings;

  if (loading) {
    return (
      <div className="py-12 text-center text-sm text-slate-400">
        Lade Dokument-Einstellungen...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-100">Dokumente</h2>
        <p className="mt-1 text-sm text-slate-400">
          OCR, Retention, LLM-Routing und Sicherheitseinstellungen.
        </p>
      </div>

      {/* Tab-Bar */}
      <div className="flex gap-1 rounded-xl border border-slate-700/60 bg-slate-900/60 p-1">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex-1 rounded-lg px-3 py-2 text-xs font-medium transition ${
              activeTab === tab.id
                ? "bg-cyan-500/20 text-cyan-300"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-5">
        {activeTab === "verarbeitung" && (
          <div>
            <SettingsField
              label="OCR aktiviert"
              description="Texterkennung bei Dokumentenupload automatisch starten"
              type="boolean"
              value={s.ocr?.enabled ?? true}
              defaultValue={true}
              module="documents"
              onChange={(v) => update("ocr.enabled", v)}
              onReset={() => reset("ocr.enabled", true)}
            />
            <SettingsField
              label="OCR Sprache"
              description="Primärsprache für Texterkennung"
              type="select"
              value={s.ocr?.language ?? "de"}
              defaultValue="de"
              options={["de", "en", "de+en"]}
              module="documents"
              onChange={(v) => update("ocr.language", v)}
              onReset={() => reset("ocr.language", "de")}
            />
            <SettingsField
              label="Qualitäts-Schwelle"
              description="Minimale OCR-Qualität – Dokumente darunter werden als fehlerhaft markiert"
              type="number"
              value={s.ocr?.quality_threshold ?? 85}
              defaultValue={85}
              min={0}
              max={100}
              unit="%"
              module="documents"
              onChange={(v) => update("ocr.quality_threshold", v)}
              onReset={() => reset("ocr.quality_threshold", 85)}
            />
            <SettingsField
              label="Auto-Klassifizierung"
              description="Dokumente automatisch nach Typ/Inhalt klassifizieren"
              type="boolean"
              value={s.classification?.auto_classify ?? true}
              defaultValue={true}
              module="documents"
              onChange={(v) => update("classification.auto_classify", v)}
              onReset={() => reset("classification.auto_classify", true)}
            />
            <SettingsField
              label="Konfidenz-Schwelle"
              description="Über diesem Wert wird die Klassifizierung automatisch gesperrt (auto-lock)"
              type="number"
              value={s.classification?.confidence_threshold ?? 90}
              defaultValue={90}
              min={0}
              max={100}
              unit="%"
              module="documents"
              onChange={(v) => update("classification.confidence_threshold", v)}
              onReset={() => reset("classification.confidence_threshold", 90)}
            />
            <SettingsField
              label="Duplikat-Erkennung"
              description="Doppelte Dokumente anhand von Inhalts-Hash automatisch erkennen"
              type="boolean"
              value={s.classification?.duplicate_detection ?? true}
              defaultValue={true}
              module="documents"
              onChange={(v) => update("classification.duplicate_detection", v)}
              onReset={() => reset("classification.duplicate_detection", true)}
            />
          </div>
        )}

        {activeTab === "retention" && (
          <div>
            <SettingsField
              label="Standard-Ablauf"
              description="Dokumente laufen nach dieser Frist ab und werden zur Archivierung markiert"
              type="number"
              value={s.retention?.default_expiry_months ?? 7}
              defaultValue={7}
              min={1}
              unit="Monate"
              module="documents"
              onChange={(v) => update("retention.default_expiry_months", v)}
              onReset={() => reset("retention.default_expiry_months", 7)}
            />
            <SettingsField
              label="Auto-Archivierung"
              description="Alte Dokumente automatisch ins Archiv verschieben"
              type="boolean"
              value={s.retention?.auto_archive ?? true}
              defaultValue={true}
              module="documents"
              onChange={(v) => update("retention.auto_archive", v)}
              onReset={() => reset("retention.auto_archive", true)}
            />
            <SettingsField
              label="Archivierung nach"
              description="Dokumente nach dieser Inaktivitätszeit archivieren"
              type="number"
              value={s.retention?.archive_after_months ?? 3}
              defaultValue={3}
              min={1}
              unit="Monate"
              module="documents"
              onChange={(v) => update("retention.archive_after_months", v)}
              onReset={() => reset("retention.archive_after_months", 3)}
            />
            <SettingsField
              label="Audit-Log Aufbewahrung"
              description="Audit-Logs werden nach dieser Zeit automatisch gelöscht"
              type="number"
              value={s.retention?.audit_log_days ?? 365}
              defaultValue={365}
              min={30}
              unit="Tage"
              module="documents"
              onChange={(v) => update("retention.audit_log_days", v)}
              onReset={() => reset("retention.audit_log_days", 365)}
            />
            <SettingsField
              label="Max. Dokumentgröße"
              description="Maximale erlaubte Dateigröße beim Upload"
              type="number"
              value={s.retention?.max_doc_size_mb ?? 50}
              defaultValue={50}
              min={1}
              unit="MB"
              module="documents"
              onChange={(v) => update("retention.max_doc_size_mb", v)}
              onReset={() => reset("retention.max_doc_size_mb", 50)}
            />
          </div>
        )}

        {activeTab === "llm" && (
          <div>
            <SettingsField
              label="Lokales LLM (Ollama)"
              description="Ollama für die Verarbeitung vertraulicher Dokumente aktivieren"
              type="boolean"
              value={s.llm?.local_llm_enabled ?? false}
              defaultValue={false}
              module="documents"
              onChange={(v) => update("llm.local_llm_enabled", v)}
              onReset={() => reset("llm.local_llm_enabled", false)}
            />
            <SettingsField
              label="Ollama URL"
              description="Endpunkt des lokalen Ollama-Servers"
              type="url"
              value={s.llm?.ollama_url ?? "http://ollama:11434"}
              defaultValue="http://ollama:11434"
              module="documents"
              onChange={(v) => update("llm.ollama_url", v)}
              onReset={() => reset("llm.ollama_url", "http://ollama:11434")}
            />
            <SettingsField
              label="Ollama Modell"
              description="Zu verwendendes lokales Sprachmodell"
              type="select"
              value={s.llm?.ollama_model ?? "llama2"}
              defaultValue="llama2"
              options={["llama2", "mistral", "phi", "gemma", "llama3"]}
              module="documents"
              onChange={(v) => update("llm.ollama_model", v)}
              onReset={() => reset("llm.ollama_model", "llama2")}
            />
            <div className="mt-4 rounded-xl border border-slate-700/50 bg-slate-950/40 px-4 py-3 text-xs text-slate-400">
              <p className="font-medium text-slate-300">Routing-Regeln:</p>
              <p className="mt-1">
                <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-red-200">VERTRAULICH</span>{" "}
                → immer lokal (Ollama) – niemals Cloud
              </p>
              <p className="mt-1">
                <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-emerald-200">PUBLIC</span>{" "}
                → Cloud LLM (Claude API)
              </p>
            </div>
          </div>
        )}

        {activeTab === "sicherheit" && (
          <div>
            <SettingsField
              label="PII-Erkennung"
              description="E-Mail, Telefon, IBAN, Steuer-ID automatisch erkennen und markieren"
              type="boolean"
              value={s.security?.pii_detection ?? true}
              defaultValue={true}
              module="documents"
              onChange={(v) => update("security.pii_detection", v)}
              onReset={() => reset("security.pii_detection", true)}
            />
            <SettingsField
              label="Audit-Logging"
              description="Alle Dokumentzugriffe und Änderungen protokollieren (empfohlen)"
              type="boolean"
              value={s.security?.audit_logging ?? true}
              defaultValue={true}
              module="documents"
              onChange={(v) => update("security.audit_logging", v)}
              onReset={() => reset("security.audit_logging", true)}
            />
            <SettingsField
              label="Doppelte Verschlüsselung"
              description="Fernet AES-128 + SQLCipher für maximale Sicherheit"
              type="boolean"
              value={s.security?.double_encryption ?? true}
              defaultValue={true}
              module="documents"
              onChange={(v) => update("security.double_encryption", v)}
              onReset={() => reset("security.double_encryption", true)}
            />
            <SettingsField
              label="Verschlüsselungs-Algorithmus"
              description="Aktiv verwendeter Verschlüsselungsstandard"
              type="readonly"
              value="Fernet AES-128"
              module="documents"
              onChange={() => {}}
            />
            <SettingsField
              label="Master-Key"
              description="Konfiguration des Hauptschlüssels"
              type="readonly"
              value="via Secret konfiguriert"
              module="documents"
              onChange={() => {}}
            />
          </div>
        )}
      </div>

      {/* Speichern */}
      <div className="flex items-center gap-4">
        <button
          onClick={() => void save()}
          disabled={saving}
          className="rounded-xl bg-gradient-to-r from-cyan-500 to-blue-500 px-6 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
        >
          {saving ? "Speichern..." : "Speichern"}
        </button>
        {message ? (
          <span
            className={`text-sm ${
              message.includes("Fehler") || message.includes("Netzwerk")
                ? "text-red-300"
                : "text-emerald-300"
            }`}
          >
            {message}
          </span>
        ) : null}
      </div>
    </div>
  );
}
