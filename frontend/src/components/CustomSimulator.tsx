import { useEffect, useState, type FormEvent } from "react";
import { CORRIDOR_DEFAULTS } from "../api";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition";
import type { CorridorId, CrashTriggerRequest } from "../types";
import { Pill } from "./ui";

const VEHICLE_TYPES = [
  "Two-Wheeler",
  "Four-Wheeler-Car",
  "Auto-Rickshaw",
  "Light-Commercial-Van",
  "Bus",
  "Heavy-Truck-Collision",
];
const LANGUAGES = ["Tamil", "Odia", "Hindi", "English"];

const CLARITY_MIN = 0.05;
const CLARITY_MAX = 0.98;
const CLARITY_GATE = 0.35;
const G_MIN = 2;
const G_MAX = 11;
const G_EXTRICATION = 8;

interface FormState {
  corridor_id: CorridorId;
  vehicle_type: string;
  peak_g_force: number;
  speech_clarity_ratio: number;
  rollover_detected: boolean;
  caller_language: string;
  caller_transcript: string;
  paramedic_transcript: string;
}

const DEFAULT_FORM: FormState = {
  corridor_id: "NH-48_CHENNAI",
  vehicle_type: "Two-Wheeler",
  peak_g_force: 7.0,
  speech_clarity_ratio: 0.80,
  rollover_detected: true,
  caller_language: "Tamil",
  caller_transcript: "Bike accident near the flyover, rider is on the road and bleeding from the head!",
  paramedic_transcript: "Male ~32, GCS 9, severe head bleed, BP 92/60",
};

function pct(value: number, min: number, max: number) {
  return ((value - min) / (max - min)) * 100;
}

export function CustomSimulator({
  open,
  onClose,
  onSubmit,
  current,
  submitting,
}: {
  open: boolean;
  onClose: () => void;
  onSubmit: (payload: CrashTriggerRequest) => void;
  current: CrashTriggerRequest | null;
  submitting: boolean;
}) {
  const [form, setForm] = useState<FormState>(DEFAULT_FORM);
  const callerSpeech = useSpeechRecognition(form.caller_language === "Tamil" ? "ta-IN" : "en-IN", {
    continuous: false,
    normalizeClinical: false,
  });
  const paramedicSpeech = useSpeechRecognition("en-IN", {
    continuous: false,
    normalizeClinical: true,
  });

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));
  const gateTripped = form.speech_clarity_ratio < CLARITY_GATE;
  const extricationLikely = form.vehicle_type === "Heavy-Truck-Collision" || form.peak_g_force >= G_EXTRICATION;
  const gatePct = pct(CLARITY_GATE, CLARITY_MIN, CLARITY_MAX);
  const extPct = pct(G_EXTRICATION, G_MIN, G_MAX);

  const loadCurrent = () => {
    if (!current) return;
    setForm({
      corridor_id: current.corridor_id,
      vehicle_type: current.vehicle_type,
      peak_g_force: Math.min(G_MAX, Math.max(G_MIN, current.peak_g_force)),
      speech_clarity_ratio: Math.min(CLARITY_MAX, Math.max(CLARITY_MIN, current.speech_clarity_ratio)),
      rollover_detected: current.rollover_detected,
      caller_language: current.caller_language,
      caller_transcript: current.caller_transcript,
      paramedic_transcript: current.paramedic_transcript ?? "",
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const corridor = CORRIDOR_DEFAULTS[form.corridor_id];
    onSubmit({
      corridor_id: form.corridor_id,
      latitude: corridor.lat,
      longitude: corridor.lon,
      peak_g_force: Number(form.peak_g_force.toFixed(1)),
      vehicle_type: form.vehicle_type,
      rollover_detected: form.rollover_detected,
      caller_language: form.caller_language,
      caller_transcript: form.caller_transcript,
      paramedic_transcript: form.paramedic_transcript.trim() || null,
      speech_clarity_ratio: Number(form.speech_clarity_ratio.toFixed(2)),
      good_samaritan_name: "Anonymous Citizen Responder",
      good_samaritan_phone: null,
      highway_km_marker: corridor.km,
      weather_condition: gateTripped ? "Heavy Rain / Dense Highway Traffic" : "Clear",
      scenario_id: "CUSTOM_SIMULATOR",
    });
  };

  const inputCls =
    "w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500";
  const labelCls = "mb-1 block text-[11px] font-bold uppercase tracking-wider text-slate-400";

  return (
    <div className="fixed inset-0 z-[2000] flex justify-end" role="dialog" aria-modal="true" aria-label="Custom Crash Simulator">
      <button type="button" aria-label="Close simulator" className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm" onClick={onClose} />
      <form
        onSubmit={handleSubmit}
        className="cz-drawer-in cz-scroll relative flex h-full w-full max-w-lg flex-col overflow-y-auto border-l border-slate-800 bg-slate-900 shadow-2xl"
      >
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-800 bg-slate-900 px-5 py-4">
          <div>
            <h2 className="text-base font-bold uppercase tracking-wider text-cyan-200">Custom Crash Simulator</h2>
            <p className="text-xs text-slate-400">
              Sends to <code className="font-mono text-slate-300">POST /api/crash/trigger</code>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={loadCurrent}
              disabled={!current}
              className="rounded-md border border-slate-700 px-2.5 py-1.5 text-xs font-semibold text-slate-300 hover:bg-slate-800 disabled:opacity-40"
            >
              Load current incident
            </button>
            <button type="button" onClick={onClose} className="rounded-md px-2 py-1 text-xl leading-none text-slate-400 hover:bg-slate-800 hover:text-slate-100">
              ×
            </button>
          </div>
        </div>

        <div className="flex flex-1 flex-col gap-5 px-5 py-5">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={labelCls} htmlFor="sim-corridor">Corridor</label>
              <select
                id="sim-corridor"
                className={inputCls}
                value={form.corridor_id}
                onChange={(e) => {
                  const c = e.target.value as CorridorId;
                  setForm((f) => ({ ...f, corridor_id: c, caller_language: CORRIDOR_DEFAULTS[c].language }));
                }}
              >
                <option value="NH-48_CHENNAI">NH-48_CHENNAI</option>
                <option value="NH-16_ODISHA">NH-16_ODISHA</option>
              </select>
            </div>
            <div>
              <label className={labelCls} htmlFor="sim-vehicle">Vehicle Type</label>
              <select id="sim-vehicle" className={inputCls} value={form.vehicle_type} onChange={(e) => set("vehicle_type", e.target.value)}>
                {VEHICLE_TYPES.map((v) => (
                  <option key={v} value={v}>{v}</option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls} htmlFor="sim-lang">Caller Language</label>
              <select id="sim-lang" className={inputCls} value={form.caller_language} onChange={(e) => set("caller_language", e.target.value)}>
                {LANGUAGES.map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </select>
            </div>
            <label className="flex cursor-pointer items-end gap-2 pb-2 text-sm font-semibold text-slate-200">
              <input
                type="checkbox"
                className="h-4 w-4 accent-rose-500"
                checked={form.rollover_detected}
                onChange={(e) => set("rollover_detected", e.target.checked)}
              />
              Rollover / ejection detected
            </label>
          </div>

          {/* Peak G */}
          <div>
            <div className="mb-1 flex items-center justify-between">
              <label className={labelCls + " mb-0"} htmlFor="sim-g">Peak G-Force</label>
              <div className="flex items-center gap-2">
                {extricationLikely && <Pill tone="amber">VEERA extrication will dispatch</Pill>}
                <span className="font-mono text-lg font-bold text-slate-100">{form.peak_g_force.toFixed(1)}G</span>
              </div>
            </div>
            <input
              id="sim-g"
              type="range"
              className="cz-range w-full"
              min={G_MIN}
              max={G_MAX}
              step={0.1}
              value={form.peak_g_force}
              onChange={(e) => set("peak_g_force", Number(e.target.value))}
              style={{
                background: `linear-gradient(to right, rgb(34 211 238) 0%, rgb(34 211 238) ${extPct}%, rgb(245 158 11) ${extPct}%, rgb(245 158 11) 100%)`,
              }}
            />
            <div className="relative mt-1 h-4 font-mono text-[10px] text-slate-500">
              <span className="absolute left-0">{G_MIN.toFixed(1)}G</span>
              <span className="absolute -translate-x-1/2 text-amber-400" style={{ left: `${extPct}%` }}>▲ 8.0G</span>
              <span className="absolute right-0">{G_MAX.toFixed(1)}G</span>
            </div>
          </div>

          {/* Speech-Band Clarity */}
          <div className={`rounded-lg border p-3 ${gateTripped ? "cz-glow-rose border-rose-500/60 bg-rose-950/30" : "border-slate-800 bg-slate-950/50"}`}>
            <div className="mb-1 flex items-center justify-between">
              <label className={labelCls + " mb-0"} htmlFor="sim-clarity">Speech-Band Clarity (300–3400 Hz)</label>
              <span className={`font-mono text-lg font-bold ${gateTripped ? "text-rose-300" : "text-slate-100"}`}>
                {Math.round(form.speech_clarity_ratio * 100)}%
              </span>
            </div>
            <input
              id="sim-clarity"
              type="range"
              className="cz-range w-full"
              min={CLARITY_MIN}
              max={CLARITY_MAX}
              step={0.01}
              value={form.speech_clarity_ratio}
              onChange={(e) => set("speech_clarity_ratio", Number(e.target.value))}
              style={{
                background: `linear-gradient(to right, rgb(244 63 94) 0%, rgb(244 63 94) ${gatePct}%, rgb(16 185 129) ${gatePct}%, rgb(16 185 129) 100%)`,
              }}
            />
            <div className="relative mt-1 h-4 font-mono text-[10px] text-slate-500">
              <span className="absolute left-0">5%</span>
              <span className="absolute -translate-x-1/2 font-bold text-rose-400" style={{ left: `${gatePct}%` }}>▲ 35% gate</span>
              <span className="absolute right-0">98%</span>
            </div>
            <p className={`mt-2 text-xs ${gateTripped ? "font-semibold text-rose-200" : "text-slate-400"}`}>
              {gateTripped
                ? "LOW SPEECH CLARITY — recommends 1-Tap Visual Emergency Icons and uses conservative kinematic G-force inference."
                : "Speech band clear (>= 35%) — voice transcripts will be parsed directly."}
            </p>
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between gap-2">
              <label className={labelCls + " mb-0"} htmlFor="sim-caller">
                Caller Transcript ({form.caller_language === "Tamil" ? "ta-IN" : "en-IN"})
              </label>
              <button
                type="button"
                disabled={!callerSpeech.supported}
                onClick={() => {
                  if (callerSpeech.listening) {
                    callerSpeech.stop();
                    return;
                  }
                  const langCode = form.caller_language === "Tamil" ? "ta-IN" : "en-IN";
                  callerSpeech.start(
                    (chunk) => setForm((f) => ({ ...f, caller_transcript: chunk })),
                    undefined,
                    langCode,
                  );
                }}
                className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold uppercase transition disabled:opacity-45 ${
                  callerSpeech.listening
                    ? "border-rose-400 bg-rose-600 text-white"
                    : "border-emerald-500/50 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25"
                }`}
              >
                {callerSpeech.listening ? "■ Stop Call" : "🎙 Speak Call"}
              </button>
            </div>
            <textarea
              id="sim-caller"
              rows={3}
              className={inputCls}
              value={callerSpeech.listening && callerSpeech.interim ? callerSpeech.interim : form.caller_transcript}
              onChange={(e) => set("caller_transcript", e.target.value)}
            />
            {callerSpeech.error && <p className="mt-1 text-[11px] text-amber-300">{callerSpeech.error}</p>}
          </div>
          <div>
            <div className="mb-1 flex items-center justify-between gap-2">
              <label className={labelCls + " mb-0"} htmlFor="sim-para">
                Paramedic Voice Note (en-IN)
              </label>
              <button
                type="button"
                disabled={!paramedicSpeech.supported}
                onClick={() => {
                  if (paramedicSpeech.listening) {
                    paramedicSpeech.stop();
                    return;
                  }
                  paramedicSpeech.start(
                    (chunk) =>
                      setForm((f) => ({
                        ...f,
                        paramedic_transcript: f.paramedic_transcript.trim()
                          ? `${f.paramedic_transcript.trim()}, ${chunk}`
                          : chunk,
                      })),
                    undefined,
                    "en-IN",
                  );
                }}
                className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold uppercase transition disabled:opacity-45 ${
                  paramedicSpeech.listening
                    ? "border-rose-400 bg-rose-600 text-white"
                    : "border-cyan-500/50 bg-cyan-500/15 text-cyan-200 hover:bg-cyan-500/25"
                }`}
              >
                {paramedicSpeech.listening ? "■ Stop Vitals" : "🎙 Speak Vitals"}
              </button>
            </div>
            <textarea
              id="sim-para"
              rows={3}
              className={inputCls + " font-mono"}
              placeholder="e.g. Male ~28, GCS 8, severe head bleed, suspected femur fracture, BP 88/54"
              value={
                paramedicSpeech.listening && paramedicSpeech.interim
                  ? `${form.paramedic_transcript ? `${form.paramedic_transcript}, ` : ""}${paramedicSpeech.interim}`
                  : form.paramedic_transcript
              }
              onChange={(e) => set("paramedic_transcript", e.target.value)}
            />
            {paramedicSpeech.error && <p className="mt-1 text-[11px] text-amber-300">{paramedicSpeech.error}</p>}
            <p className="mt-1 text-[11px] text-slate-500">
              Parsed tokens: <span className="font-mono">Male/Female ~age</span>, <span className="font-mono">GCS n</span>,{" "}
              <span className="font-mono">BP sys/dia</span>, injury keywords (head bleed, femur, pelvic, thoracic crush, entrapment…).
            </p>
          </div>
        </div>

        <div className="sticky bottom-0 flex gap-3 border-t border-slate-800 bg-slate-900 px-5 py-4">
          <button type="button" onClick={() => setForm(DEFAULT_FORM)} className="rounded-lg border border-slate-700 px-4 py-2.5 text-sm font-semibold text-slate-300 hover:bg-slate-800">
            Reset
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-rose-600 px-4 py-2.5 text-sm font-bold uppercase tracking-wider text-white shadow-lg shadow-rose-900/40 transition hover:bg-rose-500 disabled:cursor-wait disabled:opacity-60"
          >
            {submitting && <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />}
            Trigger Crash Dispatch
          </button>
        </div>
      </form>
    </div>
  );
}
