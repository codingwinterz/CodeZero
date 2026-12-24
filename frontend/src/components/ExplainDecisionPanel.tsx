import { tplShort, type Tone } from "../lib/format";
import type { CodeZeroState, DecisionReason, HospitalCandidate, HospitalStatus } from "../types";
import { Pill } from "./ui";

const STATUS: Record<HospitalStatus, { label: string; tone: Tone }> = {
  SELECTED: { label: "Chosen", tone: "emerald" },
  STABILISE_FIRST: { label: "Go here first", tone: "amber" },
  TRANSFER_TARGET: { label: "Then transfer here", tone: "cyan" },
  STANDBY: { label: "Not chosen", tone: "slate" },
  REJECTED: { label: "Rejected", tone: "rose" },
  UNVERIFIED: { label: "Unverified", tone: "slate" },
};

const COMPONENT_LABELS: [string, string][] = [
  ["tier", "Tier"],
  ["eta", "Drive time"],
  ["ct", "CT"],
  ["icu", "ICU"],
  ["blood", "Blood"],
  ["neuro", "Neuro"],
  ["penalty", "Penalties"],
  ["late", "Late arrival"],
];

const EFFECT_CLASS: Record<DecisionReason["effect"], string> = {
  SELECT: "text-emerald-200",
  REJECT: "text-rose-200",
  PENALTY: "text-amber-200",
  INFO: "text-slate-300",
};

function HospitalRow({ h, partial }: { h: HospitalCandidate; partial: boolean }) {
  const status = STATUS[h.status];
  const scored = h.capability_source !== "UNVERIFIED";
  return (
    <li className={`border-b border-slate-800 py-3 last:border-0 ${h.selected ? "bg-emerald-500/5" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-sm font-bold leading-snug text-white">{h.name}</div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-300">
            <Pill tone={status.tone}>{status.label}</Pill>
            <span>
              {tplShort(h.tpl_level)} · {h.eta_minutes.toFixed(0)} min drive
              {h.eta_source === "ESTIMATE" && " (estimate)"}
            </span>
          </div>
        </div>
        <div className="shrink-0 text-right">
          {partial ? (
            <div className="text-sm font-bold text-amber-200">Partial match</div>
          ) : (
            <>
              <div className="text-[11px] text-slate-400">Score</div>
              <div className="tabular font-mono text-base font-bold text-slate-100">
                {scored ? h.routing_score.toFixed(0) : "none"}
              </div>
            </>
          )}
        </div>
      </div>

      <ul className="mt-2 space-y-1 text-xs leading-snug">
        {h.reasons.map((r) => (
          <li key={r.code} data-reason={r.code} className={EFFECT_CLASS[r.effect]}>
            {r.message}
            {!!r.points && <span className="tabular ml-1 font-mono">({r.points.toFixed(0)})</span>}
          </li>
        ))}
      </ul>

      {scored && (
        <dl className="tabular mt-2 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-400">
          {COMPONENT_LABELS.filter(([key]) => h.score_components[key] !== undefined).map(([key, label]) => (
            <div key={key} className="flex gap-1">
              <dt>{label}</dt>
              <dd className={`font-mono ${h.score_components[key] < 0 ? "text-rose-300" : "text-slate-200"}`}>
                {h.score_components[key].toFixed(0)}
              </dd>
            </div>
          ))}
        </dl>
      )}

      {h.what_would_change && (
        <p className="mt-2 text-xs leading-snug text-sky-200">
          <span className="font-semibold">What would change this: </span>
          {h.what_would_change}
        </p>
      )}
    </li>
  );
}

export function ExplainDecisionPanel({ state }: { state: CodeZeroState }) {
  if (!state.incident_active) {
    return (
      <p className="p-6 text-center text-sm text-slate-300">
        Choose a preset from Demo Scenarios, or pick a location on the map.
      </p>
    );
  }
  const hasPresets = state.hospital_candidates.some((h) => h.capability_source === "PRESET_DATA");
  const partialMatch = state.decision_reasons.some((r) => r.code === "PARTIAL_MATCH_WITHIN_LIMIT");
  return (
    <div>
      <h3 className="text-sm font-bold text-white">Explain this decision</h3>
      <ul className="mt-1.5 space-y-1 text-xs leading-snug text-slate-300">
        {state.decision_reasons.map((r) => (
          <li key={r.code} data-reason={r.code}>{r.message}</li>
        ))}
      </ul>
      {state.hospital_candidates.length === 0 ? (
        <p className="mt-3 text-sm text-slate-300">No hospitals were found near this location.</p>
      ) : (
        <ul className="mt-2 border-t border-slate-800">
          {state.hospital_candidates.map((h) => (
            <HospitalRow key={h.hospital_id} h={h} partial={partialMatch && h.selected} />
          ))}
        </ul>
      )}
      {hasPresets && (
        <p className="mt-2 text-[11px] leading-snug text-slate-400">
          ICU snapshot (simulated). CT, ICU, blood bank and neurosurgery values are preset demo data, not a hospital feed.
          Scores only compare hospitals within one incident.
        </p>
      )}
    </div>
  );
}
