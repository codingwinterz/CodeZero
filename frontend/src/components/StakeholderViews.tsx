import { formatIST, shortHash, TIER_TONE, tplShort } from "../lib/format";
import type { CodeZeroState } from "../types";
import { DecisionBanner } from "./DecisionBanner";
import { EtaLegs } from "./EtaLegs";
import { Pill } from "./ui";

const SAFETY_STEPS = [
  {
    en: "Do NOT remove helmet or move neck/spine",
    ta: "ஹெல்மெட்டை அகற்ற வேண்டாம்; கழுத்தை அசைக்க வேண்டாம்",
  },
  {
    en: "Apply firm direct pressure to active bleeding",
    ta: "ரத்தப்போக்கின் மீது சுத்தமான துணியால் உறுதியாக அழுத்தவும்",
  },
  {
    en: "Stay clear of fast highway traffic & wave warning cloth",
    ta: "வேகமான நெடுஞ்சாலை போக்குவரத்திலிருந்து விலகி பாதுகாப்பாக நிற்கவும்",
  },
];

function Waiting({ message }: { message: string }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-300">
      {message}
    </div>
  );
}

/** What the person who stopped to help sees on their phone. */
export function BystanderPhone({ state }: { state: CodeZeroState }) {
  const pass = state.good_samaritan_pass;
  if (!state.incident_active || !pass) return <Waiting message="Waiting for an incident. This page updates by itself." />;

  return (
    <div className="space-y-3">
      <DecisionBanner state={state} />
      <EtaLegs state={state} />

      {state.selected_hospital && (
        <div
          role="status"
          className={`rounded-xl border px-3 py-2.5 text-sm font-bold ${
            state.bay_locked_at_ist
              ? "border-emerald-400/60 bg-emerald-500/20 text-emerald-100"
              : "border-slate-700 bg-[#111827] text-slate-300"
          }`}
        >
          {state.bay_locked_at_ist ? "ER ready. The trauma bay is held for this patient." : "Waiting for the ER to confirm"}
        </div>
      )}

      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-3">
        <div className="mb-2 text-xs font-bold text-amber-300">Until help arrives / பாதுகாப்பு வழிமுறைகள்</div>
        <ol className="space-y-2">
          {SAFETY_STEPS.map((step, idx) => (
            <li key={step.en} className="flex items-start gap-2">
              <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-500/20 text-xs font-bold text-amber-300">
                {idx + 1}
              </span>
              <div className="min-w-0">
                <div className="text-sm font-semibold leading-snug text-slate-100">{step.en}</div>
                <div className="mt-0.5 text-xs leading-snug text-emerald-200/90">{step.ta}</div>
              </div>
            </li>
          ))}
        </ol>
      </div>

      <div className="rounded-xl border border-emerald-500/50 bg-emerald-950/40 p-3">
        <div className="text-sm font-bold text-white">Good Samaritan Intake Receipt</div>
        <div className="text-xs text-emerald-200/90">நல்ல சமாரியன் உதவிப் பதிவு (சட்டப் பிரிவு 134A)</div>
        <div className="mt-1.5 text-[11px] text-slate-300">Reference code (verification page planned)</div>
        <div className="tabular break-all font-mono text-xs font-bold text-emerald-300">{pass.certificate_id}</div>
        <div className="tabular font-mono text-[11px] text-slate-300">{formatIST(pass.issued_at_ist)}</div>
        <div className="tabular font-mono text-[11px] text-slate-400">
          SHA-256: {shortHash(pass.verification_hash_sha256, 8, 6)}
        </div>
        <p className="mt-2 text-[11px] leading-snug text-slate-300">
          {pass.record_note} We do not store your name or phone number.
        </p>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-[11px] leading-snug text-slate-300">
          {pass.statutory_rights_summary.map((right) => <li key={right}>{right}</li>)}
        </ul>
      </div>
    </div>
  );
}

/** Wall-board for the receiving hospital. */
export function ErWallBoard({
  state,
  busy,
  onSetBayLock,
}: {
  state: CodeZeroState;
  busy: boolean;
  onSetBayLock: (locked: boolean) => void;
}) {
  const hospital = state.selected_hospital;
  const vitals = state.paramedic_vitals;
  if (!state.incident_active || !vitals) return <Waiting message="No incoming patient. This board updates by itself." />;
  if (!hospital) return <DecisionBanner state={state} />;
  const lockedAt = state.bay_locked_at_ist;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-xl font-extrabold leading-tight text-white">{hospital.name}</h3>
          <p className="mt-1 text-xs text-slate-300">
            {tplShort(hospital.tpl_level)} · Incident {state.incident_id} · {state.resolved_road_name ?? state.corridor_id}
          </p>
        </div>
        <Pill tone={lockedAt ? "emerald" : "rose"} dot pulse={!lockedAt}>
          {lockedAt ? "Bay locked" : "Incoming patient"}
        </Pill>
      </div>

      {state.recommendation !== "DIRECT_TO_TRAUMA_CENTRE" && <DecisionBanner state={state} />}
      <EtaLegs state={state} large />

      <div className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5">
        <div className="flex flex-wrap items-center gap-2.5 text-sm font-bold">
          <Pill tone={TIER_TONE[vitals.iss_risk_tier]} dot>
            {vitals.iss_risk_tier} (ISS ~{vitals.estimated_iss_score})
          </Pill>
          <span className="text-slate-100">GCS {vitals.consciousness_gcs}/15</span>
          <span className="text-cyan-300">BP {vitals.blood_pressure}</span>
          <span className="font-normal text-slate-300">{vitals.estimated_age_sex}</span>
        </div>
        <ul className="mt-2.5 flex flex-wrap gap-1.5">
          {vitals.suspected_injuries.map((inj) => (
            <li key={inj} className="rounded-md border border-rose-500/35 bg-rose-500/15 px-2.5 py-0.5 text-xs font-semibold text-rose-100">
              {inj}
            </li>
          ))}
        </ul>
      </div>

      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        {state.er_prep_checklist.map((item) => (
          <div key={item.item_id} className="rounded-xl border border-[#1F2937] bg-[#0B101B] p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-slate-100">{item.category}</span>
              <Pill tone={item.priority === "STAT" ? "rose" : "amber"}>{item.priority}</Pill>
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">{item.action}</p>
          </div>
        ))}
      </div>

      {lockedAt ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/50 bg-emerald-500/15 px-4 py-3">
          <div>
            <div className="text-sm font-bold text-emerald-100">Trauma bay locked</div>
            <div className="tabular text-xs text-emerald-300">Confirmed at {formatIST(lockedAt)}</div>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={() => onSetBayLock(false)}
            className="rounded-lg border border-emerald-500/40 px-3 py-1.5 text-xs font-bold text-emerald-200 hover:bg-emerald-500/20 disabled:opacity-50"
          >
            Release bay
          </button>
        </div>
      ) : (
        <button
          type="button"
          disabled={busy}
          onClick={() => onSetBayLock(true)}
          className="w-full rounded-xl bg-emerald-500 px-5 py-3 text-sm font-extrabold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
        >
          Acknowledge &amp; Lock Trauma Bay
        </button>
      )}
    </div>
  );
}
