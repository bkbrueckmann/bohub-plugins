"use client";

/**
 * MyPluginPage – replace with your actual plugin UI.
 *
 * Convention:
 *  - API calls go to /api/backend/api/<plugin-id>/...
 *  - Use SWR or fetch with credentials: "include"
 *  - Tailwind CSS for styling
 */

import { useEffect, useState } from "react";

interface PluginStatus {
  status: string;
  plugin: string;
}

export default function MyPluginPage() {
  const [data, setData] = useState<PluginStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/backend/api/my-plugin/status", { credentials: "include" })
      .then((r) => r.json())
      .then(setData)
      .catch((e) => setError(String(e)));
  }, []);

  if (error) return <p className="text-red-500">Error: {error}</p>;
  if (!data) return <p className="text-gray-400">Loading…</p>;

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">My Plugin</h1>
      <pre className="bg-gray-100 rounded p-4 text-sm">{JSON.stringify(data, null, 2)}</pre>
    </div>
  );
}
