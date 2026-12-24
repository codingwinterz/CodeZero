import type { CodeZeroState } from "../types";

/** One-line answer to "where is the patient going, and why". */
export function DecisionBanner({ state }: { state: CodeZeroState }) {
  const first = state.selected_hospital;
  const transfer = state.transfer_target;
  const reason = state.decision_reasons[0]?.message;

  if (state.recommendation === "NO_CAPABLE_FACILITY" || !first) {
    return (
      <div role="alert" className="rounded-lg border border-rose-400/60 bg-rose-500/15 px-3 py-2 text-sm font-bold text-rose-100">
        No verified trauma-capable facility found. Call 108.
      </div>
    );
  }
  if (state.recommendation === "DIRECT_TO_TRAUMA_CENTRE") {
    return (
      <div className="rounded-lg border border-emerald-400/50 bg-emerald-500/15 px-3 py-2 text-sm text-emerald-100">
        <strong className="text-white">Go direct to {first.name}</strong>
        {reason && <span className="ml-1.5 text-xs text-emerald-200/90">{reason}</span>}
      </div>
    );
  }
  return (
    <div role="alert" className="rounded-lg border border-amber-400/60 bg-amber-500/15 px-3 py-2 text-sm text-amber-100">
      <strong className="text-white">Stabilise first at {first.name}</strong>
      {transfer && <span>, then transfer to {transfer.name}</span>}
      {reason && <div className="mt-0.5 text-xs text-amber-200/90">{reason}</div>}
      {state.decision_reasons.some((r) => r.code === "NO_CAPABLE_FACILITY") && (
        <div className="mt-0.5 text-xs font-bold text-rose-200">
          No verified trauma-capable facility found. Call 108.
        </div>
      )}
    </div>
  );
}
