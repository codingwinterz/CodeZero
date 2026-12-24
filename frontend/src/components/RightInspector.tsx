import { useEffect, useState } from "react";
import { formatCountdown, formatIST, shortHash, TIER_TONE, tplShort } from "../lib/format";
import type { CodeZeroState, StatusStage } from "../types";
import { useToast } from "./Toast";
import { Pill } from "./ui";

const CHECKLIST_SHORT: Record<string, string> = {
  "ER-CHK-01": "Trauma Bay & CT Queue",
  "ER-CHK-02": "O-Neg Blood Bank",
  "ER-CHK-03": "Neuro / Surgical Page",
  "ER-CHK-04": "Airway & ATLS Handoff",
};

export function RightInspector({
  state,
  open,
  liveEtaSeconds,
  onClose,
  onStageChange,
}: {
  state: CodeZeroState;
  open: boolean;
  liveEtaSeconds: number | null;
  onClose: () => void;
  onStageChange: (stage: StatusStage) => void;
}) {
  const toast = useToast();
  const [checkedItems, setCheckedItems] = useState<Record<string, boolean>>({});
  const [tickEta, setTickEta] = useState<number>(0);
  const [openSections, setOpenSections] = useState({ er: true, pass: true });

  const hospital = state.selected_hospital;
  const vitals = state.paramedic_vitals;
  const pass = state.good_samaritan_pass;

  useEffect(() => {
    setCheckedItems({});
  }, [state.incident_id]);

  useEffect(() => {
    if (typeof liveEtaSeconds === "number") {
      setTickEta(liveEtaSeconds);
    } else if (hospital) {
      const base = Math.round(hospital.eta_minutes * 60);
      const startEpoch = state.created_at_epoch ?? Date.now() / 1000;
      setTickEta(Math.max(0, base - Math.max(0, Math.floor(Date.now() / 1000 - startEpoch))));
    } else {
      setTickEta(0);
    }
  }, [liveEtaSeconds, hospital, state.incident_id, state.created_at_epoch]);

  useEffect(() => {
    if (!hospital) return;
    const id = window.setInterval(() => setTickEta((s) => Math.max(0, s - 1)), 1000);
    return () => window.clearInterval(id);
  }, [hospital, state.incident_id]);

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast(`${label} copied to clipboard.`, "success");
    } catch {
      toast(`Could not access clipboard for ${label}.`, "error");
    }
  };

  const toggleCheck = (itemId: string) => {
    setCheckedItems((prev) => {
      const next = { ...prev, [itemId]: !prev[itemId] };
      const allDone =
        state.er_prep_checklist.length > 0 && state.er_prep_checklist.every((i) => next[i.item_id]);
      if (allDone && state.status_stage !== "ER_WARM_READY" && state.status_stage !== "EDAR_SUBMITTED") {
        onStageChange("ER_WARM_READY");
      }
      return next;
    });
  };

  const toggleSection = (key: keyof typeof openSections) => {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <aside
      className={`shrink-0 overflow-hidden bg-[#0B1325]/95 transition-all duration-200 ${
        open
          ? "w-full border-t border-slate-800/80 opacity-100 lg:w-[312px] lg:border-l lg:border-t-0"
          : "h-0 w-0 border-0 opacity-0 lg:h-auto lg:w-0"
      }`}
    >
      <div className="cz-scroll flex h-full w-full flex-col gap-3 overflow-y-auto p-3.5 pb-4 lg:w-[312px]">
        <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
          <div>
            <h2 className="text-xs font-bold tracking-tight text-white">ER &amp; Legal Inspector</h2>
            <p className="text-[11px] text-slate-400">Warm-Arrival · MVA Sec 134A Receipt</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            title="Collapse Inspector (])"
            className="rounded-lg border border-slate-700/70 bg-[#10192D] px-2 py-0.5 text-xs text-slate-400 transition hover:border-slate-600 hover:text-white"
          >
            ✕
          </button>
        </div>

        {!state.incident_active || !hospital || !vitals ? (
          <div className="flex min-h-40 flex-col items-center justify-center rounded-xl border border-dashed border-slate-700/70 bg-[#10192D]/50 p-5 text-center text-xs text-slate-400">
            Open <strong className="text-slate-200">Demo Scenarios ▾</strong> or click anywhere on the map to view ER Warm-Arrival tasks and the Good Samaritan Intake Receipt.
          </div>
        ) : (
          <>
            {/* 1. Hospital ER Warm-Arrival Readiness (Emerald Accent) */}
            <section className="rounded-xl border border-slate-700/60 bg-[#10192D]/95 p-3 shadow-md shadow-black/25">
              <button
                type="button"
                onClick={() => toggleSection("er")}
                className="flex w-full items-center justify-between gap-2 text-left"
              >
                <h3 className="text-xs font-bold tracking-tight text-white">ER Warm-Arrival Checklist</h3>
                <div className="flex items-center gap-1.5">
                  <Pill tone={TIER_TONE[vitals.iss_risk_tier]} dot pulse={vitals.iss_risk_tier === "CRITICAL"}>
                    {vitals.iss_risk_tier}
                  </Pill>
                  <span className="text-xs text-slate-500">{openSections.er ? "▾" : "▸"}</span>
                </div>
              </button>

              {openSections.er && (
                <div className="mt-2.5 space-y-2">
                  <div className="flex items-start justify-between gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-2">
                    <div className="min-w-0 flex-1">
                      <div className="line-clamp-2 text-xs font-bold leading-snug text-emerald-100">
                        {hospital.name}
                      </div>
                      <div className="tabular mt-0.5 text-[11px] font-medium text-emerald-300/90">
                        {tplShort(hospital.tpl_level)} · {hospital.icu_beds_available} ICU · CT ~
                        {state.projected_door_to_ct_mins?.toFixed(0) ?? "—"}m
                      </div>
                    </div>
                    <div className="shrink-0 rounded-md border border-emerald-400/40 bg-[#090F1D] px-2 py-1 text-center">
                      <div className="text-[8px] font-bold uppercase tracking-widest text-emerald-400">ETA</div>
                      <div className="tabular font-mono text-sm font-black leading-none text-emerald-200">
                        {formatCountdown(tickEta)}
                      </div>
                    </div>
                  </div>

                  {/* Vitals compact strip */}
                  <div className="grid grid-cols-3 gap-1.5">
                    <div className="rounded-lg border border-slate-800 bg-[#090F1D] px-2 py-1.5">
                      <div className="text-[9px] font-semibold uppercase text-slate-400">GCS</div>
                      <div className={`tabular font-mono text-xs font-extrabold ${vitals.consciousness_gcs <= 8 ? "text-rose-400" : "text-white"}`}>
                        {vitals.consciousness_gcs}/15
                      </div>
                    </div>
                    <div className="col-span-2 rounded-lg border border-slate-800 bg-[#090F1D] px-2 py-1.5">
                      <div className="text-[9px] font-semibold uppercase text-slate-400">Blood Pressure</div>
                      <div className="tabular truncate font-mono text-xs font-bold text-sky-300" title={vitals.blood_pressure}>
                        {vitals.blood_pressure}
                      </div>
                    </div>
                  </div>

                  {/* Interactive Department Prep Checklist */}
                  <div className="space-y-1.5 border-t border-slate-800 pt-2">
                    {state.er_prep_checklist.map((item) => {
                      const ack = !!checkedItems[item.item_id];
                      return (
                        <label
                          key={item.item_id}
                          className={`flex cursor-pointer items-start gap-2 rounded-lg border px-2 py-1.5 transition ${
                            ack
                              ? "border-emerald-500/45 bg-emerald-500/12"
                              : "border-slate-800 bg-[#090F1D]/80 hover:border-slate-700"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={ack}
                            onChange={() => toggleCheck(item.item_id)}
                            className="mt-0.5 h-3.5 w-3.5 shrink-0 accent-emerald-500"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-1">
                              <span className={`text-[11px] font-semibold ${ack ? "text-emerald-200 line-through" : "text-slate-100"}`}>
                                {CHECKLIST_SHORT[item.item_id] ?? item.category}
                              </span>
                              <span className="tabular font-mono text-[9px] font-bold text-rose-300">
                                {item.priority}
                              </span>
                            </div>
                            <p className="mt-0.5 line-clamp-1 text-[10px] text-slate-400" title={item.action}>
                              {item.action}
                            </p>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
            </section>

            {/* 2. Good Samaritan Intake Receipt (Sky/Cyan Accent) */}
            {pass && (
              <section className="rounded-xl border border-sky-400/35 bg-[#10192D]/95 p-3 shadow-md shadow-black/25">
                <button
                  type="button"
                  onClick={() => toggleSection("pass")}
                  className="flex w-full items-center justify-between gap-2 text-left"
                >
                  <div>
                    <h3 className="text-xs font-bold tracking-tight text-sky-300">
                      Good Samaritan Intake Receipt
                    </h3>
                    <p className="text-[10px] text-slate-400">
                      Cites MVA 1988 Sec 134A (2019 Amend.) &amp; MoRTH Rules 2020
                    </p>
                  </div>
                  <span className="text-xs text-slate-500">{openSections.pass ? "▾" : "▸"}</span>
                </button>

                {openSections.pass && (
                  <div className="mt-2 space-y-2">
                    <div className="space-y-1 rounded-lg border border-slate-800 bg-[#090F1D] p-2.5 font-mono text-[11px]">
                      <div className="flex justify-between gap-2">
                        <span className="text-slate-500">CERT ID</span>
                        <span className="tabular font-bold text-sky-300">{pass.certificate_id}</span>
                      </div>
                      <div className="flex justify-between gap-2">
                        <span className="text-slate-500">ISSUED</span>
                        <span className="tabular text-slate-200">{formatIST(pass.issued_at_ist)}</span>
                      </div>
                      <div className="flex justify-between gap-2">
                        <span className="text-slate-500">SHA-256</span>
                        <span className="tabular text-emerald-300" title={pass.verification_hash_sha256}>
                          {shortHash(pass.verification_hash_sha256, 10, 8)}
                        </span>
                      </div>
                    </div>

                    <p className="text-[10px] leading-snug text-slate-300/90">
                      Timestamped proof of voluntary emergency assistance citing statutory protection under Section 134A
                      of the Motor Vehicles Act, 1988 (as amended in 2019) &amp; MoRTH Good Samaritan Rules, 2020 (no
                      compulsory disclosure or hospital detention).
                    </p>

                    <button
                      type="button"
                      onClick={() =>
                        void copyText(
                          `Good Samaritan Intake Receipt ${pass.certificate_id}\nStatute: Section 134A, Motor Vehicles Act 1988 (2019 Amendment) & MoRTH Good Samaritan Rules 2020\nIST: ${pass.issued_at_ist}\nSHA-256: ${pass.verification_hash_sha256}`,
                          "Good Samaritan Receipt",
                        )
                      }
                      className="w-full rounded-lg border border-sky-400/40 bg-sky-500/15 py-1.5 text-xs font-bold text-sky-200 transition hover:bg-sky-500/25"
                    >
                      Copy Intake Receipt
                    </button>
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
