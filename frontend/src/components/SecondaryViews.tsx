import { formatIST, TIER_TONE } from "../lib/format";
import { BENCHMARK } from "../generated/metrics";
import type { IncidentSummary, StatusStage } from "../types";
import { Pill } from "./ui";

export function EdarLedgerView({
  incidents,
  onOpenIncident,
  onApproveEdar,
}: {
  incidents: IncidentSummary[];
  onOpenIncident: (incidentId: string) => void;
  onApproveEdar: (incidentId: string, stage: StatusStage) => void;
}) {
  return (
    <div className="overflow-hidden rounded-xl border border-[#1F2937] bg-[#111827]">
      <div className="flex items-center justify-between border-b border-[#1F2937] px-4 py-3">
        <div>
          <h2 className="text-sm font-bold text-slate-100">SQLite iRAD / eDAR Incident Ledger</h2>
          <p className="text-xs text-slate-400">
            {incidents.length} eDAR drafts saved locally. CCTNS/iRAD submission is planned. Fields marked preset are demo data.
          </p>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-[#1F2937] bg-[#0B101B] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <th className="px-4 py-2.5">Incident / eDAR ID</th>
              <th className="px-3 py-2.5">Road &amp; Corridor</th>
              <th className="px-3 py-2.5">ISS Tier</th>
              <th className="px-3 py-2.5">Hospital</th>
              <th className="px-3 py-2.5">Stage</th>
              <th className="px-3 py-2.5">Timestamp (IST)</th>
              <th className="px-4 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#1F2937]/80">
            {incidents.map((inc) => (
              <tr key={inc.incident_id} className="hover:bg-[#0B101B]/60">
                <td className="px-4 py-2.5 font-mono">
                  <div className="font-bold text-slate-100">{inc.incident_id}</div>
                  <div className="text-[10px] text-cyan-400">{inc.edar_case_id ?? "—"}</div>
                </td>
                <td className="px-3 py-2.5">
                  <div className="max-w-[220px] truncate font-medium text-slate-200">{inc.road_name}</div>
                  <div className="font-mono text-[10px] text-slate-500">
                    {inc.corridor_id} · {inc.peak_g_force.toFixed(1)}G · Clarity {Math.round((inc.speech_clarity_ratio ?? 0.78) * 100)}%
                  </div>
                </td>
                <td className="px-3 py-2.5">
                  <Pill tone={TIER_TONE[inc.iss_risk_tier]}>{inc.iss_risk_tier}</Pill>
                </td>
                <td className="px-3 py-2.5 text-slate-300">{inc.selected_hospital_name}</td>
                <td className="px-3 py-2.5">
                  <Pill tone={inc.status_stage === "EDAR_SUBMITTED" ? "emerald" : "amber"}>
                    {inc.status_stage === "EDAR_SUBMITTED" ? "SAVED LOCALLY" : inc.status_stage}
                  </Pill>
                </td>
                <td className="tabular px-3 py-2.5 font-mono text-[11px] text-slate-400">
                  {formatIST(inc.triggered_at_ist)}
                </td>
                <td className="px-4 py-2.5 text-right">
                  <div className="flex justify-end gap-1.5">
                    <button
                      type="button"
                      onClick={() => onOpenIncident(inc.incident_id)}
                      className="rounded border border-[#1F2937] bg-[#0B101B] px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:border-cyan-500/50"
                    >
                      Inspect
                    </button>
                    {inc.status_stage !== "EDAR_SUBMITTED" && (
                      <button
                        type="button"
                        onClick={() => onApproveEdar(inc.incident_id, "EDAR_SUBMITTED")}
                        className="rounded bg-emerald-500 px-2.5 py-1 text-[11px] font-bold text-slate-950 hover:bg-emerald-400"
                      >
                        Approve draft
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function BenchmarkBody() {
  const data = BENCHMARK;
  const runDate = new Date(data.meta.generated_at_ist).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  });
  const s = data.summary;
  const tiles = [
    { label: "Mean Engine Latency (in-process)", value: `${s.latency_end_to_end.mean_ms.toFixed(2)} ms`, sub: `p95 ${s.latency_end_to_end.p95_ms.toFixed(2)} ms`, tone: "text-cyan-300" },
    { label: "Rule-conformance (partly circular)", value: `${Math.round(s.rule_conformance.rate_pct)}%`, sub: `${s.rule_conformance.conforming}/${s.rule_conformance.critical_incidents} critical; nearest-with-CT+ICU baseline ${Math.round(s.rule_conformance.strategies.nearest_with_ct_and_icu.rate_pct)}%`, tone: "text-emerald-300" },
    { label: "Rescue Rule Check (circular)", value: `${s.extrication.accuracy_pct}%`, sub: "Label and rule are both heavy truck", tone: "text-amber-300" },
    { label: "Simulated Clarity Fallback (<35%)", value: `${s.speech_clarity_fallback.cohort_d_fallback_rate_pct}%`, sub: `${s.speech_clarity_fallback.cohorts_abc_false_fallback_rate_pct}% false fallbacks`, tone: "text-rose-300" },
  ];

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm font-semibold text-slate-200">Last benchmark run: {runDate}, this machine</p>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {tiles.map((t) => (
          <div key={t.label} className="rounded-xl border border-[#1F2937] bg-[#111827] p-3.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{t.label}</div>
            <div className={`tabular mt-1 font-mono text-2xl font-extrabold ${t.tone}`}>{t.value}</div>
            <div className="tabular mt-0.5 font-mono text-[11px] text-slate-500">{t.sub}</div>
          </div>
        ))}
      </div>

      <div className="overflow-hidden rounded-xl border border-[#1F2937] bg-[#111827]">
        <div className="flex items-center justify-between border-b border-[#1F2937] px-4 py-2.5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
            Cohort Breakdown · Synthetic Inputs (Seed {data.meta.seed})
          </h3>
          <span className="tabular font-mono text-[11px] text-emerald-300">
            {s.edar.fields_populated}/{s.edar.fields_possible} eDAR fields · est. ~{s.edar.assumed_manual_entry_min} min manual entry (assumption)
          </span>
        </div>
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-[#1F2937] bg-[#0B101B] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <th className="px-4 py-2">Cohort</th>
              <th className="px-3 py-2">Description</th>
              <th className="px-3 py-2">Tiers</th>
              <th className="px-3 py-2 text-right">Fallback</th>
              <th className="px-3 py-2 text-right">Rescue</th>
              <th className="px-4 py-2 text-right">p95 ms</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#1F2937]/80">
            {Object.entries(s.per_cohort).map(([k, c]) => (
              <tr key={k}>
                <td className="px-4 py-2.5 font-mono font-bold text-cyan-300">Cohort {k}</td>
                <td className="px-3 py-2.5 text-slate-300">{c.description}</td>
                <td className="px-3 py-2.5 font-mono text-[11px] text-slate-400">
                  {Object.entries(c.tier_distribution)
                    .map(([tier, cnt]) => `${tier}:${cnt}`)
                    .join(", ")}
                </td>
                <td className="tabular px-3 py-2.5 text-right font-mono text-rose-300">{c.fallback_triggered}</td>
                <td className="tabular px-3 py-2.5 text-right font-mono text-amber-300">{c.extrication_dispatched}</td>
                <td className="tabular px-4 py-2.5 text-right font-mono text-slate-200">{c.latency.p95_ms.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="list-disc space-y-1 pl-5 text-xs text-slate-300">
        {data.meta.notes.map((note) => <li key={note}>{note}</li>)}
      </ul>
    </div>
  );
}

const GLOSSARY: [string, string][] = [
  ["CoERS", "Centre of Excellence for Road Safety, IIT Madras"],
  ["TPL", "Trauma Care Preparedness Level (TPL-1 apex, TPL-2 district, PHC basic); our tiers, modelled on CoERS preparedness scoring"],
  ["VEERA", "heavy rescue unit. We request VEERA-type heavy rescue for heavy trucks or reported entrapment, never G-force alone (our rule)"],
  ["eDAR", "electronic Detailed Accident Report (iRAD)"],
  ["ISS", "Injury Severity Score"],
  ["GCS", "Glasgow Coma Scale"],
  ["MVA 134A", "Section 134A, Motor Vehicles Act 1988 (inserted by the 2019 Amendment)"],
];

export function BenchmarkMetricsView() {
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="text-lg font-bold tracking-tight text-slate-100">
            100-Scenario Synthetic Stress-Test (Seed 2027)
          </h2>
          <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[11px] font-bold uppercase text-amber-300">
            Simulated · Not Field Data
          </span>
        </div>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-300">
          Deterministic engine verification across 100 simulated highway crash cohorts (real road routing uses live OSM
          Overpass + OSRM)
        </p>
        <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1 border-t border-[#1F2937] pt-3 text-xs sm:grid-cols-2 xl:grid-cols-3">
          {GLOSSARY.map(([term, meaning]) => (
            <div key={term} className="flex gap-1.5">
              <dt className="shrink-0 font-mono font-bold text-cyan-300">{term}</dt>
              <dd className="text-slate-400">= {meaning}</dd>
            </div>
          ))}
        </dl>
      </div>
      <BenchmarkBody />
    </div>
  );
}
