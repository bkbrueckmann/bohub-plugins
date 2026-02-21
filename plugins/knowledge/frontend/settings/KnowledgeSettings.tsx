"use client";

import SettingsField from "@/components/Settings/SettingsField";
import { useModuleSettings } from "@/lib/useModuleSettings";

export default function KnowledgeSettings() {
  const { get, update, reset, save, loading, saving, message } =
    useModuleSettings("knowledgebase");

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-100">Wissensdatenbank</h2>
        <p className="mt-1 text-sm text-slate-400">
          Knowledge Base, Embedding-Konfiguration und Geräte-Verwaltung.
        </p>
      </div>

      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-5">
        {loading ? (
          <div className="py-8 text-center text-sm text-slate-400">Lade Einstellungen...</div>
        ) : (
          <div>
            <p className="mb-3 text-[11px] uppercase tracking-[0.2em] text-slate-500">
              Allgemein
            </p>
            <SettingsField
              label="Standard-Garantie-Warnung"
              description="Warnung anzeigen wenn Garantie innerhalb dieser Zeit abläuft"
              type="number"
              value={get("warranty_warning_days", 30)}
              defaultValue={30}
              min={7}
              unit="Tage"
              module="knowledgebase"
              onChange={(v) => update("warranty_warning_days", v)}
              onReset={() => reset("warranty_warning_days", 30)}
            />
            <SettingsField
              label="Auto-Inventar-Scan"
              description="Netzwerk-Inventar automatisch aktualisieren"
              type="boolean"
              value={get("auto_inventory_scan", true)}
              defaultValue={true}
              module="knowledgebase"
              onChange={(v) => update("auto_inventory_scan", v)}
              onReset={() => reset("auto_inventory_scan", true)}
            />
            <SettingsField
              label="Inventar-Scan-Intervall"
              description="Wie oft der Netzwerk-Scan durchgeführt wird"
              type="number"
              value={get("inventory_scan_interval", 3600)}
              defaultValue={3600}
              min={300}
              unit="Sekunden"
              module="knowledgebase"
              onChange={(v) => update("inventory_scan_interval", v)}
              onReset={() => reset("inventory_scan_interval", 3600)}
            />

            <p className="mb-3 mt-6 text-[11px] uppercase tracking-[0.2em] text-slate-500">
              Embedding & Vektor-Suche
            </p>
            <SettingsField
              label="Embedding aktiviert"
              description="Semantische Vektor-Suche über Knowledge-Einträge"
              type="boolean"
              value={get("embedding_enabled", true)}
              defaultValue={true}
              module="knowledgebase"
              onChange={(v) => update("embedding_enabled", v)}
              onReset={() => reset("embedding_enabled", true)}
            />
            <SettingsField
              label="Embedding-Modell"
              description="Sentence-Transformer-Modell für Embeddings"
              type="select"
              value={get("embedding_model", "paraphrase-multilingual-MiniLM-L12-v2")}
              defaultValue="paraphrase-multilingual-MiniLM-L12-v2"
              options={[
                "paraphrase-multilingual-MiniLM-L12-v2",
                "all-MiniLM-L6-v2",
                "all-mpnet-base-v2",
              ]}
              module="knowledgebase"
              onChange={(v) => update("embedding_model", v)}
              onReset={() => reset("embedding_model", "paraphrase-multilingual-MiniLM-L12-v2")}
            />
            <SettingsField
              label="Vector-DB Pfad"
              description="Speicherort der Embedding-Datenbank"
              type="readonly"
              value={get("vector_db_path", "/bohub-data/cache/embeddings")}
              module="knowledgebase"
              onChange={() => {}}
            />

            <p className="mb-3 mt-6 text-[11px] uppercase tracking-[0.2em] text-slate-500">
              Sicherheit & Verschlüsselung
            </p>
            <SettingsField
              label="Sensible Einträge verschlüsseln"
              description="Credentials, API-Keys und Passwörter automatisch verschlüsseln"
              type="select"
              value={get("sensitive_encryption", "always")}
              defaultValue="always"
              options={["always", "on-request", "never"]}
              module="knowledgebase"
              onChange={(v) => update("sensitive_encryption", v)}
              onReset={() => reset("sensitive_encryption", "always")}
            />
            <SettingsField
              label="Ollama Routing für vertrauliche Suche"
              description="Suche in vertraulichen Einträgen über lokales Ollama statt Cloud"
              type="boolean"
              value={get("ollama_routing_sensitive", true)}
              defaultValue={true}
              module="knowledgebase"
              onChange={(v) => update("ollama_routing_sensitive", v)}
              onReset={() => reset("ollama_routing_sensitive", true)}
            />
          </div>
        )}
      </div>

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
