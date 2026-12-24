import { useCountdown } from "../hooks/useCountdown";
import { formatCountdown } from "../lib/format";
import type { CodeZeroState } from "../types";

const ETA_SOURCE_LABEL: Record<string, string> = {
  PRESET_DATA: "preset data",
  OSRM: "OSRM route",
  GOOGLE: "Google route",
  ESTIMATE: "straight-line estimate",
};

/** Scene arrival and hospital arrival, counted separately, with the source of each number. */
export function EtaLegs({ state, large = false }: { state: CodeZeroState; large?: boolean }) {
  const scene = useCountdown(state.live_scene_eta_seconds);
  const arrival = useCountdown(state.live_eta_seconds);
  if (state.scene_eta_minutes == null) return null;

  const hospital = state.selected_hospital;
  const assumed = state.scene_eta_source !== "PRESET_BASE";
  const number = `tabular font-mono font-black leading-none ${large ? "text-3xl" : "text-lg"}`;

  return (
    <div className="grid grid-cols-2 gap-2">
      <div className="rounded-lg border border-slate-700/70 bg-[#090F1D] px-2.5 py-2">
        <div className="text-[11px] font-semibold text-slate-300">Ambulance reaches scene</div>
        <div className={`${number} mt-1 text-amber-200`}>{scene == null ? "--:--" : formatCountdown(scene)}</div>
        <div className="mt-1 text-[11px] leading-snug text-amber-300">
          {state.scene_eta_minutes.toFixed(0)} min {assumed ? "(assumed)" : `from ${state.scene_eta_base_name}`}
        </div>
      </div>
      <div className="rounded-lg border border-slate-700/70 bg-[#090F1D] px-2.5 py-2">
        <div className="text-[11px] font-semibold text-slate-300">Reaches hospital</div>
        <div className={`${number} mt-1 text-emerald-200`}>{arrival == null ? "--:--" : formatCountdown(arrival)}</div>
        <div className="mt-1 text-[11px] leading-snug text-slate-400">
          {hospital
            ? `+${hospital.eta_minutes.toFixed(0)} min drive (${ETA_SOURCE_LABEL[hospital.eta_source] ?? hospital.eta_source})`
            : "No hospital assigned"}
        </div>
      </div>
    </div>
  );
}
