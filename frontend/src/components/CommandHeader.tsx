import { useEffect, useRef, useState } from "react";
import { SCENARIOS, type ScenarioKey } from "../api";
import type { WsStatus } from "../hooks/useCodeZeroSocket";
import type { CodeZeroState } from "../types";

const ACCENT_DOT: Record<string, string> = {
  emerald: "bg-emerald-400",
  amber: "bg-amber-400",
  rose: "bg-rose-400",
};

export function CommandHeader({
  state,
  wsStatus,
  latency,
  busyKey,
  queueOpen,
  inspectorOpen,
  onToggleQueue,
  onToggleInspector,
  onScenario,
  onOpenMirror,
  onReset,
  onOpenSimulator,
}: {
  state: CodeZeroState;
  wsStatus: WsStatus;
  latency: { value: number; source: "server" | "rtt" } | null;
  busyKey: string | null;
  queueOpen: boolean;
  inspectorOpen: boolean;
  onToggleQueue: () => void;
  onToggleInspector: () => void;
  onScenario: (key: ScenarioKey) => void;
  onOpenMirror: () => void;
  onReset: () => void;
  onOpenSimulator: () => void;
}) {
  const connected = wsStatus === "CONNECTED";
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  const activeScenario = SCENARIOS.find((s) => s.key === state.scenario_key);
  const scenarioBusy = SCENARIOS.some((s) => s.key === busyKey);

  return (
    <header className="relative z-[1500] flex h-[54px] shrink-0 items-center justify-between gap-3 border-b border-slate-800/80 bg-[#0B1325]/95 px-4 backdrop-blur">
      {/* Left: Brand + WS + Engine Latency + Panel Toggles */}
      <div className="flex min-w-0 items-center gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-rose-500 to-rose-600 font-mono text-xs font-extrabold tracking-tight text-white shadow-md shadow-rose-900/40">
            C0
          </div>
          <span className="text-sm font-extrabold tracking-tight text-white">CodeZero</span>
          <span className="hidden rounded-full border border-sky-400/35 bg-sky-500/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-sky-300 sm:inline-block">
            Golden-Hour OS
          </span>
        </div>

        <div className="h-4 w-px bg-slate-800" />

        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${
              connected
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/40 bg-amber-500/10 text-amber-300"
            }`}
          >
            <span className="relative flex h-1.5 w-1.5">
              {connected && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              )}
              <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${connected ? "bg-emerald-400" : "bg-amber-400"}`} />
            </span>
            {connected ? "Live Stream" : wsStatus === "CONNECTING" ? "Connecting" : "Reconnecting"}
          </span>

          <span
            title={latency?.source === "rtt"
                ? "Time from sending the request to getting the answer"
                : "Server time to run the four rule engines once for this case. Leaves out the network and map lookups. One run, so it is usually slower than the benchmark average."}
            className="tabular hidden items-center gap-1.5 rounded-full border border-slate-700/70 bg-[#10192D] px-2.5 py-0.5 text-[11px] font-semibold text-slate-300 md:inline-flex"
          >
            <span className="text-slate-400">{latency?.source === "rtt" ? "Request time" : "Rule time, this case"}</span>
            <span className="font-mono text-sky-300">{latency ? `${latency.value.toFixed(2)} ms` : "—"}</span>
          </span>
        </div>

        <div className="hidden h-4 w-px bg-slate-800 sm:block" />

        {/* Collapsible Panel Toggles */}
        <div className="hidden items-center gap-1.5 sm:flex">
          <button
            type="button"
            onClick={onToggleQueue}
            title="Toggle Incident Queue (Shortcut: [)"
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
              queueOpen
                ? "border-sky-400/50 bg-sky-500/15 text-sky-200"
                : "border-slate-700/70 bg-[#10192D] text-slate-300 hover:border-slate-600 hover:text-white"
            }`}
          >
            <span>Queue</span>
            <kbd className="rounded bg-[#090F1D] px-1 font-mono text-[10px] text-slate-400">[</kbd>
          </button>
          <button
            type="button"
            onClick={onToggleInspector}
            title="Toggle ER & Legal Inspector (Shortcut: ])"
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
              inspectorOpen
                ? "border-sky-400/50 bg-sky-500/15 text-sky-200"
                : "border-slate-700/70 bg-[#10192D] text-slate-300 hover:border-slate-600 hover:text-white"
            }`}
          >
            <span>ER &amp; Legal</span>
            <kbd className="rounded bg-[#090F1D] px-1 font-mono text-[10px] text-slate-400">]</kbd>
          </button>
        </div>
      </div>

      {/* Right: Demo Scenarios Dropdown + Bystander & ER Gradient Pill + New Incident */}
      <div className="flex shrink-0 items-center gap-2">
        <div ref={menuRef} className="relative">
          <button
            type="button"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            disabled={busyKey !== null}
            onClick={() => setMenuOpen((o) => !o)}
            className="flex items-center gap-2 rounded-lg border border-slate-700/80 bg-[#10192D] px-3 py-1.5 text-xs font-semibold text-slate-100 transition hover:border-sky-400/50 hover:bg-[#15223B] disabled:cursor-wait disabled:opacity-60"
          >
            {scenarioBusy ? (
              <span className="h-3 w-3 animate-spin rounded-full border-2 border-sky-400 border-t-transparent" />
            ) : activeScenario ? (
              <span className={`h-2 w-2 rounded-full ${ACCENT_DOT[activeScenario.accent]}`} />
            ) : null}
            <span>{activeScenario ? `Demo: ${activeScenario.label}` : "Demo Scenarios"}</span>
            <span className="text-[11px] text-slate-400">▾</span>
          </button>

          {menuOpen && (
            <div
              role="menu"
              className="absolute right-0 top-[calc(100%+6px)] z-[1600] w-72 overflow-hidden rounded-xl border border-slate-700/80 bg-[#10192D] p-1.5 shadow-2xl shadow-black/60"
            >
              <div className="px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Deterministic Highway Presets
              </div>
              {SCENARIOS.map((s) => {
                const isCurrent = state.scenario_key === s.key;
                return (
                  <button
                    key={s.key}
                    type="button"
                    role="menuitem"
                    data-preset={s.key}
                    onClick={() => {
                      setMenuOpen(false);
                      onScenario(s.key);
                    }}
                    className={`flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left transition ${
                      isCurrent ? "bg-sky-500/15 text-sky-100" : "text-slate-200 hover:bg-slate-800/70"
                    }`}
                  >
                    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${ACCENT_DOT[s.accent]}`} />
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-bold">{s.label}</div>
                      <div className="truncate text-[11px] text-slate-400">{s.fullLabel}</div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={onReset}
          disabled={busyKey !== null}
          title="Clear the current incident on every connected screen"
          className="rounded-lg border border-slate-700/80 bg-[#10192D] px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-slate-500 disabled:opacity-60"
        >
          Reset demo
        </button>

        <button
          type="button"
          onClick={onOpenMirror}
          className="flex items-center gap-1.5 rounded-lg border border-emerald-400/50 bg-gradient-to-r from-emerald-500/20 to-sky-500/20 px-3 py-1.5 text-xs font-bold text-emerald-100 shadow-sm shadow-emerald-950/40 transition hover:from-emerald-500/30 hover:to-sky-500/30"
        >
          <span>📱 Bystander &amp; ER View</span>
        </button>

        <button
          type="button"
          onClick={onOpenSimulator}
          className="flex items-center gap-1.5 rounded-lg bg-sky-400 px-3 py-1.5 text-xs font-bold text-slate-950 shadow-sm shadow-sky-950/50 transition hover:bg-sky-300"
        >
          <span>+ New Incident</span>
        </button>
      </div>
    </header>
  );
}
