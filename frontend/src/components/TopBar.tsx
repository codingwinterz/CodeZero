import { SCENARIOS, type ScenarioKey } from "../api";
import type { WsStatus } from "../hooks/useCodeZeroSocket";
import type { CodeZeroState } from "../types";
import { Pill } from "./ui";

const SCENARIO_STYLES: Record<string, { idle: string; active: string }> = {
  emerald: {
    idle: "border-emerald-500/40 text-emerald-200 hover:bg-emerald-500/15 hover:border-emerald-400",
    active: "border-emerald-400 bg-emerald-500/20 text-emerald-100 ring-2 ring-emerald-400/40",
  },
  amber: {
    idle: "border-amber-500/40 text-amber-200 hover:bg-amber-500/15 hover:border-amber-400",
    active: "border-amber-400 bg-amber-500/20 text-amber-100 ring-2 ring-amber-400/40",
  },
  rose: {
    idle: "border-rose-500/40 text-rose-200 hover:bg-rose-500/15 hover:border-rose-400",
    active: "border-rose-400 bg-rose-500/20 text-rose-100 ring-2 ring-rose-400/40",
  },
};

export function TopBar({
  state,
  wsStatus,
  latency,
  busyKey,
  onScenario,
  onOpenSimulator,
}: {
  state: CodeZeroState;
  wsStatus: WsStatus;
  latency: { value: number; source: "server" | "rtt" } | null;
  busyKey: string | null;
  onScenario: (key: ScenarioKey) => void;
  onOpenSimulator: () => void;
}) {
  const connected = wsStatus === "CONNECTED";

  return (
    <header className="shrink-0 border-b border-slate-800 bg-slate-950/95 px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="flex h-10 items-center gap-2 rounded-lg bg-rose-600 px-3 shadow-lg shadow-rose-900/40">
            <span className="font-mono text-lg font-black tracking-tight text-white">Code</span>
            <span className="rounded bg-white px-1.5 font-mono text-lg font-black text-rose-600">Zero</span>
          </div>
          <div className="leading-tight">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-200">Live Emergency Command Console</div>
            <div className="text-[11px] text-slate-400">IIT Madras RSIC 2027 — Theme 03: Emergency Care That Saves Crash Victims</div>
          </div>
        </div>

        {/* Live status badges */}
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone={connected ? "emerald" : "amber"} dot pulse title={`WebSocket: ${wsStatus}`}>
            {connected ? "LIVE WS CONNECTED" : wsStatus === "CONNECTING" ? "CONNECTING" : "RECONNECTING"}
          </Pill>
          <Pill
            tone="cyan"
            title={
              latency?.source === "rtt"
                ? "Browser→backend HTTP round-trip (backend did not report engine latency)"
                : "Server-side engine pipeline execution time for the latest incident"
            }
          >
            {latency?.source === "rtt" ? "RTT" : "Pipeline Latency"}{" "}
            <span className="font-mono normal-case">{latency ? `${latency.value.toFixed(2)} ms` : "—"}</span>
          </Pill>
          <Pill tone={state.incident_id ? "rose" : "slate"} dot={!!state.incident_id} pulse={!!state.incident_id}>
            Incident <span className="font-mono normal-case">{state.incident_id ?? "NONE"}</span>
          </Pill>
        </div>

        {/* Scenario controls */}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {SCENARIOS.map((s) => {
            const styles = SCENARIO_STYLES[s.accent];
            const active = state.scenario_key === s.key;
            const busy = busyKey === s.key;
            return (
              <button
                key={s.key}
                type="button"
                disabled={busyKey !== null}
                onClick={() => onScenario(s.key)}
                className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-bold transition disabled:cursor-wait disabled:opacity-60 ${
                  active ? styles.active : `bg-slate-900 ${styles.idle}`
                }`}
              >
                {busy && <span className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent" />}
                {s.label}
              </button>
            );
          })}
          <button
            type="button"
            onClick={onOpenSimulator}
            className="flex items-center gap-2 rounded-lg border border-cyan-500/50 bg-cyan-500/10 px-3 py-2 text-xs font-bold text-cyan-200 transition hover:bg-cyan-500/20"
          >
            <span aria-hidden>⚙</span> Custom Crash Simulator
          </button>
        </div>
      </div>
    </header>
  );
}
