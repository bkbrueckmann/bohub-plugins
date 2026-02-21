"use client";

export type ManagedDevice = {
  id: string;
  name: string;
  type: string;
  ip?: string;
  mac?: string;
  description?: string;
  vendor?: string;
  model?: string;
  serial_number?: string;
  purchase_date?: string;
  warranty_until?: string;
  invoice_document_id?: string;
  invoice_query?: string;
  docs_links?: string[];
  active?: boolean;
};

type KnowledgeDeviceEditorProps = {
  form: ManagedDevice;
  editDeviceId: string | null;
  deviceMessage: string;
  deviceBusy: boolean;
  managedDevices: ManagedDevice[];
  onFormChange: (f: Partial<ManagedDevice>) => void;
  onNew: () => void;
  onSave: () => void;
  onDelete: (id: string) => void;
  onEdit: (device: ManagedDevice) => void;
};

export default function KnowledgeDeviceEditor({
  form,
  editDeviceId,
  deviceMessage,
  deviceBusy,
  managedDevices,
  onFormChange,
  onNew,
  onSave,
  onDelete,
  onEdit,
}: KnowledgeDeviceEditorProps) {
  const inputCls = "rounded-xl border border-slate-700/60 bg-slate-950/60 px-4 py-3 text-sm text-slate-100 outline-none focus:border-cyan-400/40";

  return (
    <section id="k-editor" className="glass-card rounded-3xl p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Geraete-Editor</h2>
        <button
          type="button"
          onClick={onNew}
          className="rounded-xl border border-slate-600/60 bg-slate-900/40 px-3 py-2 text-xs uppercase tracking-[0.2em] text-slate-200 hover:bg-slate-800/60"
        >
          Neu
        </button>
      </div>
      {deviceMessage ? <p className="mt-2 text-xs text-cyan-200">{deviceMessage}</p> : null}

      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <input value={form.id} onChange={(e) => onFormChange({ id: e.target.value })} placeholder="ID (z.B. nas-ds916)" className={inputCls} />
        <input value={form.name} onChange={(e) => onFormChange({ name: e.target.value })} placeholder="Name" className={inputCls} />
        <select value={form.type} onChange={(e) => onFormChange({ type: e.target.value })} className={inputCls}>
          <option value="nas">NAS</option>
          <option value="router">Router</option>
          <option value="kamera">Kamera</option>
          <option value="tv">TV</option>
          <option value="handy">Handy</option>
          <option value="iot">IoT</option>
          <option value="netzwerk">Netzwerk</option>
          <option value="storage">Storage</option>
        </select>
        <input value={form.vendor ?? ""} onChange={(e) => onFormChange({ vendor: e.target.value })} placeholder="Hersteller" className={inputCls} />
        <input value={form.model ?? ""} onChange={(e) => onFormChange({ model: e.target.value })} placeholder="Modell" className={inputCls} />
        <input value={form.serial_number ?? ""} onChange={(e) => onFormChange({ serial_number: e.target.value })} placeholder="Seriennummer" className={inputCls} />
        <input value={form.ip ?? ""} onChange={(e) => onFormChange({ ip: e.target.value })} placeholder="IP" className={inputCls} />
        <input value={form.mac ?? ""} onChange={(e) => onFormChange({ mac: e.target.value })} placeholder="MAC" className={inputCls} />
        <input type="date" value={form.purchase_date ?? ""} onChange={(e) => onFormChange({ purchase_date: e.target.value })} className={inputCls} />
        <input type="date" value={form.warranty_until ?? ""} onChange={(e) => onFormChange({ warranty_until: e.target.value })} className={inputCls} />
        <input value={form.invoice_document_id ?? ""} onChange={(e) => onFormChange({ invoice_document_id: e.target.value })} placeholder="Rechnung Dokument-ID" className={inputCls} />
        <input value={form.invoice_query ?? ""} onChange={(e) => onFormChange({ invoice_query: e.target.value })} placeholder="Rechnung Suchbegriff" className={inputCls} />
      </div>
      <textarea
        value={form.description ?? ""}
        onChange={(e) => onFormChange({ description: e.target.value })}
        placeholder="Beschreibung / Notizen"
        className={`mt-3 min-h-20 w-full ${inputCls}`}
      />
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={onSave}
          disabled={deviceBusy}
          className="rounded-xl border border-cyan-300/40 bg-cyan-500/15 px-4 py-2 text-sm text-cyan-100 hover:bg-cyan-400/25 disabled:opacity-60"
        >
          {deviceBusy ? "Speichern..." : editDeviceId ? "Aktualisieren" : "Anlegen"}
        </button>
        {editDeviceId ? (
          <button
            type="button"
            onClick={() => onDelete(editDeviceId)}
            disabled={deviceBusy}
            className="rounded-xl border border-red-300/40 bg-red-500/15 px-4 py-2 text-sm text-red-100 hover:bg-red-400/25 disabled:opacity-60"
          >
            Loeschen
          </button>
        ) : null}
      </div>

      <div className="mt-4 max-h-72 space-y-2 overflow-y-auto pr-1">
        {managedDevices.map((device) => (
          <div key={device.id} className="rounded-xl border border-slate-700/60 bg-slate-900/50 px-3 py-2 text-sm">
            <div className="flex items-center justify-between gap-3">
              <p className="font-semibold">{device.name}</p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => onEdit(device)}
                  className="rounded-lg border border-emerald-300/40 bg-emerald-500/10 px-2 py-1 text-xs text-emerald-200 hover:bg-emerald-500/20"
                >
                  Bearbeiten
                </button>
                <button
                  type="button"
                  onClick={() => onDelete(device.id)}
                  className="rounded-lg border border-red-300/40 bg-red-500/10 px-2 py-1 text-xs text-red-200 hover:bg-red-500/20"
                >
                  Loeschen
                </button>
              </div>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              ID: {device.id} | Typ: {device.type} | Garantie: {device.warranty_until ?? "--"} | Rechnung: {device.invoice_document_id ?? "--"}
            </p>
          </div>
        ))}
        {managedDevices.length === 0 ? (
          <p className="text-sm text-slate-400">Noch keine manuell gepflegten Geraete.</p>
        ) : null}
      </div>
    </section>
  );
}
