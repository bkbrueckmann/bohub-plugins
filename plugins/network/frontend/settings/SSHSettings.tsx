"use client";
import SettingsField from "@/components/Settings/SettingsField";
import { useModuleSettings } from "@/lib/useModuleSettings";

export default function SSHSettings() {
  const { get, update, reset, save, loading, saving, message } = useModuleSettings("ssh");

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-100">SSH & Self-Heal</h2>
        <p className="mt-1 text-sm text-slate-400">Allowlists, Verbindungslimits und Timeout.</p>
      </div>
      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-5">
        {loading ? (
          <div className="py-8 text-center text-sm text-slate-400">Lade Einstellungen...</div>
        ) : (
          <div>
            <SettingsField
              label="Allowlist-Muster"
              description="fnmatch-Patterns, eine Zeile pro Eintrag"
              type="textarea"
              value={get("allowlist", "")}
              defaultValue=""
              module="ssh"
              onChange={(v) => update("allowlist", v)}
              onReset={() => reset("allowlist", "")}
            />
            <SettingsField
              label="Max. Verbindungen"
              type="number"
              value={get("max_connections", 10)}
              defaultValue={10}
              min={1}
              module="ssh"
              onChange={(v) => update("max_connections", v)}
              onReset={() => reset("max_connections", 10)}
            />
            <SettingsField
              label="Timeout"
              type="number"
              value={get("timeout", 30)}
              defaultValue={30}
              min={5}
              unit="Sekunden"
              module="ssh"
              onChange={(v) => update("timeout", v)}
              onReset={() => reset("timeout", 30)}
            />
            <SettingsField
              label="Self-Heal aktiviert"
              description="Automatische Reparatur bei Verbindungsproblemen"
              type="boolean"
              value={get("selfheal_enabled", true)}
              defaultValue={true}
              module="ssh"
              onChange={(v) => update("selfheal_enabled", v)}
              onReset={() => reset("selfheal_enabled", true)}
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
          <span className={`text-sm ${message.includes("Fehler") || message.includes("Netzwerk") ? "text-red-300" : "text-emerald-300"}`}>
            {message}
          </span>
        ) : null}
      </div>
    </div>
  );
}
