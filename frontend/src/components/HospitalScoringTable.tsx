import { formatIST, tplShort } from "../lib/format";
import type { CodeZeroState, HospitalHeartbeat } from "../types";
import { CapabilityBadge, Pill } from "./ui";

export function HospitalScoringTable({
  state,
  heartbeats,
  lastHeartbeatIst,
}: {
  state: CodeZeroState;
  heartbeats: Record<string, HospitalHeartbeat>;
  lastHeartbeatIst: string | null;
}) {
  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-bold tracking-tight text-white">
            Hospital Routing Decisions
          </h3>
          {state.extrication_unit_dispatched && (
            <span className="cz-glow-amber rounded-full border border-amber-400/60 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-bold text-amber-200">
              ⚠ VEERA Rescue Dispatched
            </span>
          )}
        </div>
        <div className="tabular flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
          <span className="inline-flex items-center gap-1 text-emerald-400">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            Live ICU
          </span>
          <span className="font-mono text-slate-400">
            {lastHeartbeatIst ? formatIST(lastHeartbeatIst).replace(/.*,\s*/, "") : "Syncing..."}
          </span>
        </div>
      </div>

      {state.extrication_unit_dispatched && state.extrication_reason && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-950/35 px-3 py-2 text-xs leading-snug text-amber-100">
          <span className="font-bold text-amber-300">VEERA Hydraulic Rescue: </span>
          {state.extrication_reason}
        </div>
      )}

      {state.hospital_candidates.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-700/70 bg-[#0B1325]/60 p-6 text-center text-sm text-slate-400">
          Choose a preset from <strong className="text-slate-200">Demo Scenarios ▾</strong>, click on the map, or search any Indian city to score nearby trauma centres.
        </div>
      ) : (
        <div className="flex flex-col gap-2.5">
          {state.hospital_candidates.map((h) => {
            const isSelected = h.selected || h.status === "SELECTED";
            const isRejected = h.status === "REJECTED";
            const hb = heartbeats[h.hospital_id];
            const icu = hb ? hb.icu_beds_available : h.icu_beds_available;
            const shortTpl = tplShort(h.tpl_level);

            const cardCls = isSelected
              ? "border-emerald-500/55 bg-gradient-to-br from-emerald-950/50 via-[#10192D] to-[#10192D] shadow-lg shadow-emerald-950/30 ring-1 ring-emerald-500/20"
              : isRejected
                ? "border-rose-500/45 bg-gradient-to-br from-rose-950/35 via-[#10192D] to-[#10192D]"
                : "border-slate-700/60 bg-[#10192D]/80 hover:border-slate-600/80";

            return (
              <div key={h.hospital_id} className={`rounded-xl border p-3 transition ${cardCls}`}>
                {/* Row 1: Hospital Name + Tier + Decision Pill + Score */}
                <div className="flex items-start justify-between gap-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`text-sm font-bold leading-snug ${
                          isSelected ? "text-emerald-100" : isRejected ? "text-rose-100" : "text-slate-100"
                        }`}
                      >
                        {h.name}
                      </span>
                      <Pill tone={shortTpl === "TPL-1" ? "emerald" : shortTpl === "TPL-2" ? "cyan" : "slate"}>
                        {shortTpl}
                      </Pill>
                      {isSelected && (
                        <Pill tone="emerald" dot>
                          Selected
                        </Pill>
                      )}
                      {isRejected && <Pill tone="rose">Bypassed</Pill>}
                      {!isSelected && !isRejected && <Pill tone="slate">Standby</Pill>}
                    </div>

                    {/* Row 2: Capability Pills + Distance/ETA */}
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <CapabilityBadge ok={h.has_ct_scan} label="CT" />
                      <CapabilityBadge ok={icu > 0} label={`ICU: ${icu}`} />
                      <CapabilityBadge ok={h.has_blood_bank} label="Blood" />
                      <CapabilityBadge ok={h.has_neurosurgery} label="Neuro" />
                      <span className="tabular ml-1 font-mono text-[11px] font-semibold text-slate-300">
                        · {Math.round(h.eta_minutes)} min ({h.distance_km.toFixed(1)} km)
                      </span>
                    </div>
                  </div>

                  {/* Score Badge */}
                  <div
                    className={`shrink-0 rounded-lg border px-2.5 py-1 text-center ${
                      isSelected
                        ? "border-emerald-500/45 bg-emerald-500/15"
                        : isRejected
                          ? "border-rose-500/40 bg-rose-500/10"
                          : "border-slate-700/80 bg-[#090F1D]"
                    }`}
                  >
                    <div className="text-[9px] font-bold uppercase tracking-wider text-slate-400">Score</div>
                    <div
                      className={`tabular font-mono text-base font-extrabold leading-tight ${
                        isSelected ? "text-emerald-300" : isRejected ? "text-rose-400" : "text-sky-300"
                      }`}
                    >
                      {h.routing_score.toFixed(0)}
                    </div>
                  </div>
                </div>

                {/* Row 3: Clinical Rationale / Bypass Explanation */}
                {isSelected && h.selection_rationale && (
                  <p className="mt-2 border-t border-emerald-500/20 pt-1.5 text-xs leading-snug text-emerald-200/90">
                    {h.selection_rationale}
                  </p>
                )}
                {isRejected && h.rejection_reason && (
                  <p className="mt-2 rounded-lg border border-rose-500/30 bg-rose-950/40 px-2.5 py-1.5 text-xs leading-snug text-rose-200">
                    {h.rejection_reason}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
