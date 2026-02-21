"use client";
import SettingsField from "@/components/Settings/SettingsField";
import { useModuleSettings } from "@/lib/useModuleSettings";

export default function NetworkDevicesSettings() {
  const { get, update, reset, save, loading, saving, message } = useModuleSettings("networkdevices");

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-100">Netzwerkgeräte</h2>
        <p className="mt-1 text-sm text-slate-400">Inventar, Scan und Geräte-Discovery.</p>
      </div>
      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-5">
        {loading ? (
          <div className="py-8 text-center text-sm text-slate-400">Lade Einstellungen...</div>
        ) : (
          <div>
            <SettingsField
              label="Auto-Discovery aktiviert"
              type="boolean"
              value={get("auto_discovery", true)}
              defaultValue={true}
              module="networkdevices"
              onChange={(v) => update("auto_discovery", v)}
              onReset={() => reset("auto_discovery", true)}
            />
            <SettingsField
              label="Scan-Intervall"
              type="number"
              value={get("scan_interval", 3600)}
              defaultValue={3600}
              min={300}
              unit="Sekunden"
              module="networkdevices"
              onChange={(v) => update("scan_interval", v)}
              onReset={() => reset("scan_interval", 3600)}
            />
            <SettingsField
              label="Netzwerk-Bereich"
              description="CIDR-Notation"
              type="text"
              value={get("network_range", "192.168.178.0/24")}
              defaultValue="192.168.178.0/24"
              module="networkdevices"
              onChange={(v) => update("network_range", v)}
              onReset={() => reset("network_range", "192.168.178.0/24")}
            />
            <SettingsField
              label="Ping-Timeout"
              type="number"
              value={get("ping_timeout", 1)}
              defaultValue={1}
              min={1}
              max={10}
              unit="Sekunden"
              module="networkdevices"
              onChange={(v) => update("ping_timeout", v)}
              onReset={() => reset("ping_timeout", 1)}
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
