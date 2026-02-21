"use client";

import { KeyboardEvent, MouseEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

type NetworkCardProps = {
  sshData: {
    port: number;
    allowlist_size: number;
  };
  systemHealth: string;
};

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

export default function NetworkDashboardCard({ sshData, systemHealth }: NetworkCardProps) {
  const router = useRouter();

  const networkState = systemHealth === "ok" ? "ok" : "warning";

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
      aria-label="Netzwerk und SSH öffnen"
      onClick={(event) => handleCardClick(event, "/network")}
      onKeyDown={(event) => handleCardKeyDown(event, "/network")}
    >
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs uppercase tracking-[0.3em] text-slate-400">Netzwerk & SSH</p>
        <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${statusToneClasses(networkState)}`}>
          {statusLabel(networkState)}
        </span>
      </div>
      <p className="mt-4 text-2xl font-semibold">Network Overview</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="glass-card px-4 py-3 text-sm text-slate-300">SSH Port: {sshData.port}</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300">SSH Allowlist: {sshData.allowlist_size} Regeln</div>
        <div className="glass-card px-4 py-3 text-sm text-slate-300 sm:col-span-2">Gesamt-Status: {systemHealth}</div>
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        <Link href="/network" className="glass-card px-4 py-2 text-xs uppercase tracking-[0.2em] text-slate-300">
          Netzwerk Scan
        </Link>
        <Link href="/settings?tab=network" className="glass-card px-4 py-2 text-xs uppercase tracking-[0.2em] text-slate-300">
          Network Settings
        </Link>
      </div>
    </article>
  );
}
