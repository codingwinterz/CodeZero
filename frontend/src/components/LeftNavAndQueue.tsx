import { useEffect, useState } from "react";
import { formatCountdown, TIER_TONE } from "../lib/format";
import type { IncidentSummary, StatusStage } from "../types";
import { Pill } from "./ui";

export type NavTab = "workbench" | "map" | "edar" | "benchmarks";
type QueueFilter = "all" | "active" | "filed";

const NAV_ITEMS: { id: NavTab; label: string; icon: string }[] = [
  { id: "workbench", label: "Workbench", icon: "⊞" },
  { id: "map", label: "Live Map", icon: "◎" },
  { id: "edar", label: "eDAR Ledger", icon: "▤" },
  { id: "benchmarks", label: "Benchmark", icon: "◈" },
];

const STAGE_STYLE: Record<StatusStage, { label: string; cls: string }> = {
  TRIAGED: { label: "TRIAGED", cls: "text-cyan-300 border-cyan-500/35 bg-cyan-500/10" },
  AMBULANCE_EN_ROUTE: { label: "EN ROUTE", cls: "text-amber-300 border-amber-500/35 bg-amber-500/10" },
  ER_WARM_READY: { label: "ER READY", cls: "text-rose-300 border-rose-500/35 bg-rose-500/10" },
  EDAR_SUBMITTED: { label: "eDAR SAVED", cls: "text-emerald-300 border-emerald-500/35 bg-emerald-500/10" },
};

export function LeftNavAndQueue({
  activeTab,
  onTabChange,
  queueOpen,
  onToggleQueue,
  incidents,
  activeIncidentId,
  onSelectIncident,
}: {
  activeTab: NavTab;
  onTabChange: (tab: NavTab) => void;
  queueOpen: boolean;
  onToggleQueue: () => void;
  incidents: IncidentSummary[];
  activeIncidentId: string | null;
  onSelectIncident: (incidentId: string) => void;
}) {
  const [nowSec, setNowSec] = useState(() => Math.floor(Date.now() / 1000));
  const [filter, setFilter] = useState<QueueFilter>("all");

  useEffect(() => {
    const id = window.setInterval(() => setNowSec(Math.floor(Date.now() / 1000)), 1000);
    return () => window.clearInterval(id);
  }, []);

  const filtered = incidents.filter((inc) => {
    if (filter === "active") return inc.status_stage !== "EDAR_SUBMITTED";
    if (filter === "filed") return inc.status_stage === "EDAR_SUBMITTED";
    return true;
  });

  const activeCount = incidents.filter((i) => i.status_stage !== "EDAR_SUBMITTED").length;
  const filedCount = incidents.length - activeCount;

  return (
    <aside className="flex shrink-0 border-r border-[#1F2937] bg-[#0B101B]">
      {/* 60px Left Navigation Rail */}
      <nav
        aria-label="Primary Navigation"
        className="flex w-[60px] shrink-0 flex-col items-center gap-1.5 border-r border-[#1F2937] py-3"
      >
        {NAV_ITEMS.map((item) => {
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onTabChange(item.id)}
              title={item.label}
              className={`group relative flex h-11 w-11 flex-col items-center justify-center rounded-lg text-[10px] font-semibold transition ${
                active
                  ? "bg-[#111827] text-cyan-300 ring-1 ring-cyan-500/35"
                  : "text-slate-500 hover:bg-[#111827]/70 hover:text-slate-200"
              }`}
            >
              {active && <span className="absolute -left-[9px] top-2.5 h-6 w-0.5 rounded-r bg-cyan-400" />}
              <span className="text-base leading-none">{item.icon}</span>
              <span className="mt-1 text-[8px] uppercase tracking-wider">{item.label.split(" ")[0]}</span>
            </button>
          );
        })}

        <div className="mt-auto">
          <button
            type="button"
            onClick={onToggleQueue}
            title={queueOpen ? "Collapse Queue ([)" : "Expand Queue ([)"}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#1F2937] bg-[#111827] font-mono text-xs text-slate-400 transition hover:border-cyan-500/40 hover:text-cyan-200"
          >
            {queueOpen ? "«" : "»"}
          </button>
        </div>
      </nav>

      {/* Collapsible 272px Live Incident Queue */}
      <div
        className={`flex shrink-0 flex-col overflow-hidden bg-[#0D1320] transition-all duration-200 ${
          queueOpen ? "w-[272px] opacity-100" : "w-0 opacity-0"
        }`}
      >
        <div className="w-[272px] shrink-0 border-b border-[#1F2937] px-3.5 py-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xs font-bold uppercase tracking-[0.12em] text-slate-100">Incident Queue</h2>
              <p className="text-[11px] text-slate-500">Saved in SQLite · refreshes every 2 s</p>
            </div>
            <span className="tabular rounded border border-[#1F2937] bg-[#111827] px-2 py-0.5 font-mono text-xs font-bold text-cyan-300">
              {incidents.length}
            </span>
          </div>

          {/* Filter Pills */}
          <div className="mt-2.5 grid grid-cols-3 gap-1 rounded-lg border border-[#1F2937] bg-[#090D16] p-0.5">
            {(
              [
                ["all", `All (${incidents.length})`],
                ["active", `Active (${activeCount})`],
                ["filed", `Filed (${filedCount})`],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setFilter(key)}
                className={`rounded-md py-1 text-[10px] font-semibold transition ${
                  filter === key
                    ? "bg-[#111827] text-cyan-200 shadow-sm ring-1 ring-cyan-500/30"
                    : "text-slate-500 hover:text-slate-300"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="cz-scroll w-[272px] flex-1 space-y-2.5 overflow-y-auto p-3">
          {filtered.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#1F2937] p-5 text-center text-xs text-slate-500">
              {incidents.length === 0
                ? "No incidents yet. Trigger a scenario or search a location on the map."
                : "No incidents match this filter."}
            </div>
          ) : (
            filtered.map((inc) => {
              const selected = inc.incident_id === activeIncidentId;
              const elapsed = Math.max(0, nowSec - Math.floor(inc.created_at_epoch));
              const stage = STAGE_STYLE[inc.status_stage] ?? STAGE_STYLE.TRIAGED;
              return (
                <button
                  key={inc.incident_id}
                  type="button"
                  onClick={() => onSelectIncident(inc.incident_id)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    selected
                      ? "border-cyan-500/60 bg-[#111827] ring-1 ring-cyan-500/25"
                      : "border-[#1F2937] bg-[#111827]/55 hover:border-slate-700 hover:bg-[#111827]"
                  }`}
                >
                  {/* Line 1: Incident ID + Severity Pill */}
                  <div className="flex items-center justify-between gap-2">
                    <span className="tabular font-mono text-xs font-bold text-slate-100">{inc.incident_id}</span>
                    <Pill tone={TIER_TONE[inc.iss_risk_tier]} className="px-1.5 py-0 text-[10px]">
                      {inc.iss_risk_tier}
                    </Pill>
                  </div>

                  {/* Line 2: Road Name + Elapsed Timer & Stage Badge */}
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <span className="min-w-0 flex-1 truncate text-xs font-medium text-slate-300" title={inc.road_name}>
                      {inc.road_name}
                    </span>
                    <span className="tabular shrink-0 font-mono text-[11px] text-slate-400" title="Golden-Hour elapsed">
                      ⏱ {formatCountdown(elapsed)}
                    </span>
                  </div>

                  <div className="mt-2 flex items-center justify-between gap-1.5">
                    <span className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold ${stage.cls}`}>
                      {stage.label}
                    </span>
                    <div className="flex items-center gap-1.5 font-mono text-[10px]">
                      {inc.fallback_triggered && <span className="text-rose-400">1-Tap!</span>}
                      {inc.extrication_unit_dispatched && <span className="text-amber-400">HEAVY RESCUE</span>}
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>
    </aside>
  );
}
