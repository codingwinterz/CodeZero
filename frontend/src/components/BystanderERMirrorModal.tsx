import { useEffect, useMemo, useState } from "react";
import { formatCountdown, formatIST, shortHash, TIER_TONE, tplShort } from "../lib/format";
import type { CodeZeroState } from "../types";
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

const BAY_TASK_LABELS: Record<string, string> = {
  "ER-CHK-01": "Trauma Bay & CT Gantry",
  "ER-CHK-02": "O-Neg Blood Bank (MTP)",
  "ER-CHK-03": "Neurosurgery / Trauma Team",
  "ER-CHK-04": "Airway & ATLS Handoff",
};

/**
 * Deterministic 21x21 QR-style SVG pattern seeded from the SHA-256 certificate hash
 * with standard 3-corner finder patterns so bystanders can flash it to police on scene.
 */
function DeterministicQrSvg({ seed }: { seed: string }) {
  const cells = useMemo(() => {
    const size = 21;
    const grid: boolean[][] = Array.from({ length: size }, () => Array(size).fill(false));

    const drawFinder = (r0: number, c0: number) => {
      for (let r = 0; r < 7; r += 1) {
        for (let c = 0; c < 7; c += 1) {
          const border = r === 0 || r === 6 || c === 0 || c === 6;
          const inner = r >= 2 && r <= 4 && c >= 2 && c <= 4;
          grid[r0 + r][c0 + c] = border || inner;
        }
      }
    };

    drawFinder(0, 0);
    drawFinder(0, size - 7);
    drawFinder(size - 7, 0);

    const isReserved = (r: number, c: number) =>
      (r < 8 && c < 8) || (r < 8 && c >= size - 8) || (r >= size - 8 && c < 8);

    // Deterministic bit stream from seed string
    let bitIdx = 0;
    const cleanSeed = seed || "CODEZERO-MVA-134A";
    for (let r = 0; r < size; r += 1) {
      for (let c = 0; c < size; c += 1) {
        if (isReserved(r, c)) continue;
        const ch = cleanSeed.charCodeAt(bitIdx % cleanSeed.length);
        const bit = ((ch >> (bitIdx % 6)) ^ ((r * 7 + c * 13) & 1)) & 1;
        grid[r][c] = bit === 1;
        bitIdx += 1;
      }
    }

    const rects: { x: number; y: number }[] = [];
    for (let r = 0; r < size; r += 1) {
      for (let c = 0; c < size; c += 1) {
        if (grid[r][c]) rects.push({ x: c, y: r });
      }
    }
    return rects;
  }, [seed]);

  return (
    <svg
      viewBox="-1 -1 23 23"
      className="h-24 w-24 shrink-0 rounded-md bg-white p-1 shadow-sm"
      role="img"
      aria-label="Good Samaritan MVA Section 134A Verification QR"
    >
      {cells.map((cell, i) => (
        <rect key={i} x={cell.x} y={cell.y} width={1} height={1} fill="#090D16" />
      ))}
    </svg>
  );
}

export function BystanderERMirrorModal({
  open,
  onClose,
  state,
  liveEtaSeconds,
}: {
  open: boolean;
  onClose: () => void;
  state: CodeZeroState;
  liveEtaSeconds: number | null;
}) {
  const [lockedByIncident, setLockedByIncident] = useState<Record<string, string>>({});
  const [tickEta, setTickEta] = useState<number>(0);

  const hospital = state.selected_hospital;
  const vitals = state.paramedic_vitals;
  const pass = state.good_samaritan_pass;
  const incId = state.incident_id ?? "";
  const lockedAtIst = incId ? lockedByIncident[incId] ?? null : null;

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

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
    if (!open || !hospital) return;
    const id = window.setInterval(() => setTickEta((s) => Math.max(0, s - 1)), 1000);
    return () => window.clearInterval(id);
  }, [open, hospital, state.incident_id]);

  if (!open) return null;

  const handleLockBay = () => {
    if (!incId) return;
    const nowIst = formatIST(new Date().toISOString());
    setLockedByIncident((prev) => ({ ...prev, [incId]: nowIst }));
  };

  return (
    <div
      className="fixed inset-0 z-[2100] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Bystander and ER Mobile Mirror"
    >
      <button
        type="button"
        aria-label="Close Bystander and ER View"
        className="absolute inset-0 bg-[#04070D]/80 backdrop-blur-sm"
        onClick={onClose}
      />

      <div className="relative flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-[#1F2937] bg-[#0B101B] shadow-2xl">
        {/* Modal Header */}
        <div className="flex shrink-0 items-center justify-between gap-3 border-b border-[#1F2937] bg-[#090D16] px-5 py-3.5">
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/15 text-base text-cyan-300 ring-1 ring-cyan-500/35">
              📱
            </span>
            <div>
              <h2 className="text-sm font-extrabold uppercase tracking-wider text-slate-100">
                Bystander &amp; ER Live Mobile Mirror
              </h2>
              <p className="text-xs text-slate-400">
                Real-time end-user view synced to active incident {state.incident_id ?? "(Standby)"}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#1F2937] bg-[#111827] px-3 py-1.5 font-mono text-xs font-bold text-slate-300 transition hover:border-slate-600 hover:text-white"
          >
            Close (Esc)
          </button>
        </div>

        {/* Modal Body */}
        <div className="cz-scroll flex-1 overflow-y-auto p-5">
          {!state.incident_active || !hospital || !vitals || !pass ? (
            <div className="rounded-xl border border-dashed border-[#1F2937] p-12 text-center text-sm text-slate-400">
              No active crash incident selected. Trigger a scenario from <strong className="text-slate-200">Scenarios ▾</strong> or search any location on the map to preview the live Bystander Phone &amp; ER Trauma Wall-Board.
            </div>
          ) : (
            <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
              {/* LEFT SIDE: Bystander Smartphone Screen (Tamil & English) */}
              <div className="flex flex-col items-center lg:col-span-5">
                <div className="mb-2 font-mono text-[11px] font-bold uppercase tracking-widest text-emerald-300">
                  Bystander Smartphone · Tamil &amp; English
                </div>

                {/* Smartphone Frame */}
                <div className="w-full max-w-[375px] overflow-hidden rounded-[32px] border-[6px] border-slate-800 bg-[#090D16] shadow-2xl ring-1 ring-slate-700/60">
                  {/* Phone Notch / Status Bar */}
                  <div className="flex items-center justify-between border-b border-[#1F2937] bg-[#0B101B] px-5 py-2 font-mono text-[10px] text-slate-400">
                    <span>108 · CodeZero</span>
                    <div className="h-3 w-16 rounded-full bg-slate-900 ring-1 ring-slate-800" />
                    <span className="text-emerald-400">5G · LIVE</span>
                  </div>

                  <div className="space-y-3 p-3.5">
                    {/* Good Samaritan Intake Receipt (Section 134A MVA 1988 / 2019 Amendment) */}
                    <div className="rounded-xl border border-emerald-500/50 bg-gradient-to-br from-emerald-950/60 via-[#0F172A] to-[#090D16] p-3">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <span className="rounded bg-emerald-500/20 px-2 py-0.5 font-mono text-[10px] font-extrabold uppercase tracking-wider text-emerald-300">
                          ⚖ Good Samaritan Receipt
                        </span>
                        <span className="font-mono text-[9px] font-bold text-cyan-300">MVA SEC 134A</span>
                      </div>

                      <div className="flex items-center gap-3">
                        <DeterministicQrSvg seed={`${pass.certificate_id}:${pass.verification_hash_sha256}`} />
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="text-xs font-extrabold leading-tight text-white">
                            Good Samaritan Intake Receipt
                          </div>
                          <div className="text-[10px] font-semibold text-emerald-200/90">
                            நல்ல சமாரியன் உதவிப் பதிவு (சட்டப் பிரிவு 134A)
                          </div>
                          <div className="tabular break-all font-mono text-[10px] font-bold text-emerald-300">
                            {pass.certificate_id}
                          </div>
                          <div className="tabular font-mono text-[9px] text-slate-400">
                            {formatIST(pass.issued_at_ist)}
                          </div>
                          <div className="tabular font-mono text-[9px] text-cyan-300/90">
                            SHA-256: {shortHash(pass.verification_hash_sha256, 8, 6)}
                          </div>
                        </div>
                      </div>
                      <p className="mt-2 border-t border-emerald-500/20 pt-1.5 text-[9.5px] leading-snug text-slate-300">
                        Cites statutory protection under Section 134A of the Motor Vehicles Act, 1988 (as amended in
                        2019) &amp; MoRTH Good Samaritan Rules, 2020 — timestamped proof of voluntary assistance; no
                        compulsory disclosure or hospital detention.
                      </p>
                    </div>

                    {/* Live Ambulance Dispatch Status */}
                    <div className="rounded-xl border border-cyan-500/35 bg-cyan-950/25 p-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-bold uppercase text-cyan-300">
                          <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
                          Ambulance Dispatched
                        </span>
                        <span className="tabular rounded bg-[#090D16] px-2 py-0.5 font-mono text-[11px] font-extrabold text-cyan-200">
                          ETA {Math.max(1, Math.round(hospital.eta_minutes))} MIN
                        </span>
                      </div>
                      <div className="mt-1.5 text-xs font-bold leading-snug text-slate-100">
                        Routing to {hospital.name}
                      </div>
                      <div className="mt-0.5 text-[10px] text-slate-400">
                        108 ஆம்புலன்ஸ் புறப்பட்டது · {tplShort(hospital.tpl_level)}
                      </div>
                    </div>

                    {/* 3 Bilingual Golden-Hour Safety Instructions */}
                    <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-3">
                      <div className="mb-2 font-mono text-[10px] font-bold uppercase tracking-wider text-amber-300">
                        Golden-Hour Safety Steps / பாதுகாப்பு வழிமுறைகள்
                      </div>
                      <ul className="space-y-2">
                        {SAFETY_STEPS.map((step, idx) => (
                          <li key={idx} className="flex items-start gap-2 rounded-lg border border-[#1F2937] bg-[#0B101B] p-2">
                            <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-amber-500/20 font-mono text-[10px] font-bold text-amber-300">
                              {idx + 1}
                            </span>
                            <div className="min-w-0">
                              <div className="text-[11px] font-bold leading-snug text-slate-100">{step.en}</div>
                              <div className="mt-0.5 text-[10px] leading-snug text-emerald-200/80">{step.ta}</div>
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              </div>

              {/* RIGHT SIDE: Receiving Hospital ER Trauma Bay Wall-Board */}
              <div className="flex flex-col lg:col-span-7">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-mono text-[11px] font-bold uppercase tracking-widest text-rose-300">
                    Receiving Hospital ER Trauma Bay Wall-Board
                  </span>
                  {lockedAtIst ? (
                    <Pill tone="emerald" dot>
                      ER BAY LOCKED · TEAM STANDING BY
                    </Pill>
                  ) : (
                    <Pill tone="rose" dot pulse>
                      INCOMING PRE-ALERT
                    </Pill>
                  )}
                </div>

                <div className="rounded-2xl border border-[#1F2937] bg-[#111827] p-5 shadow-xl">
                  {/* Top Hospital Banner + Giant ETA */}
                  <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#1F2937] pb-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Pill tone="emerald">{tplShort(hospital.tpl_level)}</Pill>
                        <span className="font-mono text-xs text-slate-400">
                          {hospital.icu_beds_available} Open Trauma ICU Beds
                        </span>
                      </div>
                      <h3 className="mt-1.5 text-xl font-extrabold leading-tight text-white">
                        {hospital.name}
                      </h3>
                      <p className="mt-1 font-mono text-xs text-slate-400">
                        Incident {state.incident_id} · {state.resolved_road_name ?? state.corridor_id}
                      </p>
                    </div>

                    <div className="shrink-0 rounded-xl border border-cyan-500/45 bg-[#090D16] px-4 py-2.5 text-center">
                      <div className="font-mono text-[10px] font-bold uppercase tracking-widest text-cyan-400">
                        INCOMING ETA ({Math.round(hospital.eta_minutes)} MIN)
                      </div>
                      <div className="tabular mt-0.5 font-mono text-3xl font-black leading-none text-cyan-200">
                        {formatCountdown(tickEta)}
                      </div>
                    </div>
                  </div>

                  {/* High-Contrast Patient Severity Strip */}
                  <div className="mt-4 rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2.5 font-mono text-sm font-extrabold">
                        <Pill tone={TIER_TONE[vitals.iss_risk_tier]} dot pulse={vitals.iss_risk_tier === "CRITICAL"}>
                          {vitals.iss_risk_tier} (ISS ~{vitals.estimated_iss_score})
                        </Pill>
                        <span className="text-slate-100">GCS {vitals.consciousness_gcs}/15</span>
                        <span className="text-slate-500">·</span>
                        <span className="text-cyan-300">BP {vitals.blood_pressure}</span>
                      </div>
                      <span className="font-mono text-xs text-slate-300">{vitals.estimated_age_sex}</span>
                    </div>

                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {vitals.suspected_injuries.map((inj, idx) => (
                        <span
                          key={idx}
                          className="rounded-md border border-rose-500/35 bg-rose-500/15 px-2.5 py-0.5 text-xs font-semibold text-rose-100"
                        >
                          {inj}
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Active ER Preparation Checklist */}
                  <div className="mt-4">
                    <div className="mb-2.5 flex items-center justify-between">
                      <h4 className="font-mono text-xs font-bold uppercase tracking-wider text-slate-300">
                        Active Trauma Bay Preparation Checklist
                      </h4>
                      <span className="font-mono text-[11px] text-emerald-300">
                        {state.er_prep_checklist.length}/4 Units Pre-Alerted
                      </span>
                    </div>

                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                      {state.er_prep_checklist.map((item) => (
                        <div
                          key={item.item_id}
                          className={`rounded-xl border p-3 transition ${
                            lockedAtIst
                              ? "border-emerald-500/45 bg-emerald-950/25"
                              : "border-[#1F2937] bg-[#0B101B]"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-extrabold text-slate-100">
                              {BAY_TASK_LABELS[item.item_id] ?? item.category}
                            </span>
                            <Pill tone={lockedAtIst ? "emerald" : item.priority === "STAT" ? "rose" : "amber"}>
                              {lockedAtIst ? "LOCKED" : item.priority}
                            </Pill>
                          </div>
                          <p className="mt-1.5 text-xs leading-relaxed text-slate-300">{item.action}</p>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Acknowledge & Lock Trauma Bay Action */}
                  <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#1F2937] pt-4">
                    {lockedAtIst ? (
                      <div className="flex flex-1 flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/50 bg-emerald-500/15 px-4 py-3">
                        <div className="flex items-center gap-2.5">
                          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-emerald-500 font-bold text-slate-950">
                            ✓
                          </span>
                          <div>
                            <div className="font-mono text-xs font-extrabold uppercase tracking-wider text-emerald-200">
                              ER BAY LOCKED · TEAM STANDING BY
                            </div>
                            <div className="tabular font-mono text-[11px] text-emerald-300/85">
                              Confirmed at {lockedAtIst}
                            </div>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setLockedByIncident((prev) => {
                              const copy = { ...prev };
                              delete copy[incId];
                              return copy;
                            })
                          }
                          className="rounded border border-emerald-500/40 px-2.5 py-1 font-mono text-[10px] font-bold text-emerald-200 hover:bg-emerald-500/20"
                        >
                          Reset
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={handleLockBay}
                        className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 py-3 text-sm font-extrabold uppercase tracking-wider text-slate-950 shadow-lg shadow-emerald-950/50 transition hover:bg-emerald-400"
                      >
                        <span>✓ Acknowledge &amp; Lock Trauma Bay</span>
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
