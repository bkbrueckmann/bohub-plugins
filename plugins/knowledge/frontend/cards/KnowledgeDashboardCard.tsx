"use client";

import { KeyboardEvent, MouseEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

type KnowledgeCardProps = {
  knowledgeData: {
    items: unknown[];
    problems: unknown[];
    sources: unknown[];
  } | null;
  dsmCatalog: {
    reachable?: boolean;
    api_count?: number;
    required_api_count?: number;
    group_count?: number;
  } | null;
  digitalLegacy: {
    vault?: { enabled?: boolean };
    continuity_ai?: { confidence?: number };
    posthumous_messages?: { count?: number };
  } | null;
};

function getNestedArrayLength(source: unknown, path: string[]): number {
  let current: unknown = source;
  for (const key of path) {
    const record = current as Record<string, unknown> | null;
    if (!record || !(key in record)) {
      return 0;
    }
    current = record[key];
  }
  return Array.isArray(current) ? current.length : 0;
}

function getNestedBoolean(source: unknown, path: string[], fallback = false): boolean {
  let current: unknown = source;
  for (const key of path) {
    const record = current as Record<string, unknown> | null;
    if (!record || !(key in record)) {
      return fallback;
    }
    current = record[key];
  }
  return typeof current === "boolean" ? current : fallback;
}

function getNestedNumber(source: unknown, path: string[], fallback = 0): number {
  let current: unknown = source;
  for (const key of path) {
    const record = current as Record<string, unknown> | null;
    if (!record || !(key in record)) {
      return fallback;
    }
    current = record[key];
  }
  return typeof current === "number" && Number.isFinite(current) ? current : fallback;
}

function statusToneClasses(state: string): string {
  const value = state.toLowerCase();
  if (["ok", "good", "stable", "reachable", "enabled"].includes(value)) {
    return "border-emerald-300/30 bg-emerald-500/20 text-emerald-200";
  }
  if (["warning", "medium", "degraded", "partial"].includes(value)) {
    return "border-amber-300/30 bg-amber-500/20 text-amber-200";
  }
  if (["critical", "error", "failed", "down"].includes(value)) {
    return "border-red-300/30 bg-red-500/20 text-red-200";
  }
  return "border-slate-500/40 bg-slate-800/70 text-slate-300";
}

function statusLabel(state: string): string {
  const value = state.toLowerCase();
  if (["ok", "good", "stable", "reachable", "enabled", "info"].includes(value)) return "Stabil";
  if (["warning", "medium", "degraded", "partial"].includes(value)) return "Warnung";
  if (["critical", "error", "failed", "down"].includes(value)) return "Kritisch";
  return "Unbekannt";
}

function formatPercent(value: number): string {
  return `${Math.max(0, Math.min(100, value * 100)).toFixed(0)}%`;
}

export default function KnowledgeDashboardCard({ knowledgeData, dsmCatalog, digitalLegacy }: KnowledgeCardProps) {
  const router = useRouter();

  const knowledgeItems = getNestedArrayLength(knowledgeData, ["items"]);
  const knowledgeProblems = getNestedArrayLength(knowledgeData, ["problems"]);
  const knowledgeSources = getNestedArrayLength(knowledgeData, ["sources"]);

  const catalogReachable = getNestedBoolean(dsmCatalog, ["reachable"], false);
  const catalogApiCount = getNestedNumber(dsmCatalog, ["api_count"], 0);
  const catalogRequiredCount = getNestedNumber(dsmCatalog, ["required_api_count"], 0);
  const catalogGroupCount = getNestedNumber(dsmCatalog, ["group_count"], 0);

  const legacyVaultEnabled = getNestedBoolean(digitalLegacy, ["vault", "enabled"], false);
  const legacyContinuity = getNestedNumber(digitalLegacy, ["continuity_ai", "confidence"], 0);
  const legacyMessages = getNestedNumber(digitalLegacy, ["posthumous_messages", "count"], 0);

  const catalogState = catalogReachable ? "ok" : "error";
  const knowledgeState = knowledgeProblems > 0 ? "warning" : knowledgeItems > 0 ? "ok" : "unknown";
  const knowledgeApiState =
    catalogState === "error" ? "error" : knowledgeState === "warning" ? "warning" : knowledgeState === "ok" ? "ok" : "unknown";

  const cardInteractiveSelector =
    "a,button,input,select,textarea,[role='button'],[data-no-card-nav='true']";

  const handleCardClick = (event: MouseEvent<HTMLElement>, href: string) => {
    const target = event.target as HTMLElement | null;
    if (target?.closest(cardInteractiveSelector)) {
      return;
    }
    router.push(href);
  };

  const handleCardKeyDown = (event: KeyboardEvent<HTMLElement>, href: string) => {
    if (event.key !== "Enter" && event.key !== " ") {
      return;
    }
    const target = event.target as HTMLElement | null;
    if (target && target !== event.currentTarget && target.closest(cardInteractiveSelector)) {
      return;
    }
    event.preventDefault();
    router.push(href);
  };

  return (
    <article
      className="glass-card cursor-pointer p-6 transition hover:-translate-y-0.5"
      role="link"
      tabIndex={0}
      aria-label="Legacy und Wissenssystem öffnen"
      onClick={(event) => handleCardClick(event, "/knowledge")}
      onKeyDown={(event) => handleCardKeyDown(event, "/knowledge")}
    >
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs uppercase tracking-[0.3em] text-slate-400">Phase 101-112 Legacy & Wissenssystem</p>
        <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${statusToneClasses(knowledgeApiState)}`}>
          {statusLabel(knowledgeApiState)}
        </span>
      </div>
      <p className="mt-4 text-2xl font-semibold">Legacy, Knowledge, API-Katalog</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="glass-card px-4 py-3 text-sm text-slate-300">Vault: {legacyVaultEnabled ? "aktiv" : "aus"}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">Continuity: {formatPercent(legacyContinuity)}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">Nachrichten: {legacyMessages}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">Knowledge Items: {knowledgeItems}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">Problemhinweise: {knowledgeProblems}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">Quellen: {knowledgeSources}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">DSM APIs gesamt: {catalogApiCount}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">Pflicht-APIs: {catalogRequiredCount}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300 sm:col-span-2">API Gruppen: {catalogGroupCount}</div>
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        <Link href="/knowledge" className="glass-card px-4 py-2 text-xs uppercase tracking-[0.2em] text-slate-300">
          Wissensdatenbank
        </Link>
        <Link href="/settings?tab=documents" className="glass-card px-4 py-2 text-xs uppercase tracking-[0.2em] text-slate-300">
          Dokumente
        </Link>
        <Link href="/dsm" className="glass-card px-4 py-2 text-xs uppercase tracking-[0.2em] text-slate-300">
          DSM Monitor
        </Link>
      </div>
    </article>
  );
}
