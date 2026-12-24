import { useEffect, useRef, useState } from "react";
import { SPEECH_CLARITY_THRESHOLD } from "../hooks/useSpeechClarityMonitor";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition";
import type { CodeZeroState } from "../types";
import { Pill } from "./ui";

export type CallerLangOption = "Tamil" | "English";

const CALLER_SAMPLES: Record<CallerLangOption, string> = {
  Tamil:
    "ஐயோ! ஸ்ரீபெரும்புதூர் NH-48 பாலம் அருகே பைக் விபத்து! ஒருவர் கீழே விழுந்து தலையில் பலத்த ரத்தம் வருகிறது, மயக்கமாக இருக்கிறார்!",
  English:
    "Emergency! High-speed two-wheeler crash near Sriperumbudur NH-48 flyover! Rider is unconscious on the road with severe head bleeding!",
};

export const VISUAL_TRIAGE_ICONS = [
  { id: "Trauma/Bleeding", icon: "🩸", label: "Trauma / Bleeding", sub: "Severe hemorrhage" },
  { id: "Unconscious", icon: "🧠", label: "Unconscious", sub: "Unresponsive / Head injury" },
  { id: "Multi-Vehicle", icon: "🚛", label: "Multi-Vehicle", sub: "Entrapment / Mass casualty" },
  { id: "Cardiac/Breathing", icon: "🫀", label: "Cardiac / Breathing", sub: "Airway / Chest distress" },
] as const;

export interface ClarityMonitorHandle {
  active: boolean;
  liveClarity: number | null;
  error: string | null;
  start: () => Promise<void>;
  stop: () => void;
}

export function VoiceAudioConsole({
  state,
  monitor,
  manualClarity,
  onManualClarityChange,
  updating,
  onUpdateVitals,
  onDispatchCallerCall,
  onDispatchVisualIcons,
}: {
  state: CodeZeroState;
  monitor: ClarityMonitorHandle;
  manualClarity: number;
  onManualClarityChange: (ratio: number) => void;
  updating: boolean;
  onUpdateVitals: (paramedicNote: string, speechClarityRatio: number) => void;
  onDispatchCallerCall: (callerTranscript: string, callerLanguage: CallerLangOption, speechClarityRatio: number) => void;
  onDispatchVisualIcons: (icons: string[], speechClarityRatio: number) => void;
}) {
  const vitals = state.paramedic_vitals;
  const input = state.crash_input;

  const [callerLang, setCallerLang] = useState<CallerLangOption>("Tamil");
  const [callerText, setCallerText] = useState("");
  const [note, setNote] = useState("");
  const [selectedIcons, setSelectedIcons] = useState<string[]>([]);

  const callerSpeech = useSpeechRecognition(callerLang === "Tamil" ? "ta-IN" : "en-IN", {
    continuous: false,
    normalizeClinical: false,
    enabled: !state.demo_offline,
  });
  const paramedicSpeech = useSpeechRecognition("en-IN", {
    continuous: true,
    normalizeClinical: true,
    enabled: !state.demo_offline,
  });

  useEffect(() => {
    setNote(input?.paramedic_transcript ?? "");
    setCallerText(input?.caller_transcript ?? "");
    setSelectedIcons(input?.visual_triage_icons ?? []);
    if (input?.caller_language) {
      setCallerLang(input.caller_language.toLowerCase().startsWith("ta") ? "Tamil" : "English");
    }
  }, [state.incident_id, input?.paramedic_transcript, input?.caller_transcript, input?.caller_language, input?.visual_triage_icons]);

  const effectiveClarity = monitor.active && monitor.liveClarity !== null ? monitor.liveClarity : manualClarity;
  const effectiveClarityRef = useRef(effectiveClarity);
  effectiveClarityRef.current = effectiveClarity;
  const callerLangRef = useRef(callerLang);
  callerLangRef.current = callerLang;

  const clarityPct = Math.round(Math.min(100, Math.max(0, effectiveClarity * 100)));
  const thresholdPct = Math.round(SPEECH_CLARITY_THRESHOLD * 100);
  const lowClarity = effectiveClarity < SPEECH_CLARITY_THRESHOLD;

  const toggleIcon = (id: string) => {
    setSelectedIcons((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleCallerMic = () => {
    if (callerSpeech.listening) {
      callerSpeech.stop();
      return;
    }
    if (!monitor.active) {
      void monitor.start();
    }
    const langCode = callerLang === "Tamil" ? "ta-IN" : "en-IN";
    setCallerText("");
    callerSpeech.start(
      (chunk) => {
        setCallerText((prev) => (prev.trim() ? `${prev.trim()} ${chunk}` : chunk));
      },
      (finalText) => {
        if (finalText.trim()) {
          setCallerText(finalText.trim());
          onDispatchCallerCall(
            finalText.trim(),
            callerLangRef.current,
            Number(effectiveClarityRef.current.toFixed(2)),
          );
        }
      },
      langCode,
    );
  };

  const handleInsertSample = () => {
    setCallerText(CALLER_SAMPLES[callerLang]);
  };

  const toggleParamedicSpeech = () => {
    if (paramedicSpeech.listening) {
      paramedicSpeech.stop();
      return;
    }
    paramedicSpeech.start((chunk) => {
      setNote((prev) => (prev.trim() ? `${prev.trim()}, ${chunk}` : chunk));
    });
  };

  const displayedCallerValue =
    callerSpeech.listening && callerSpeech.interim
      ? callerText.trim()
        ? `${callerText.trim()} ${callerSpeech.interim}`
        : callerSpeech.interim
      : callerText;

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
            Dual-Mode Highway Triage (Voice + 1-Tap Visual Icons)
          </h3>
          {vitals?.fallback_triggered && (
            <Pill tone="rose" dot pulse>
              LOW CLARITY · USE 1-TAP ICONS
            </Pill>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => (monitor.active ? monitor.stop() : void monitor.start())}
            className={`rounded-md border px-2.5 py-1 font-mono text-[11px] font-bold uppercase transition ${
              monitor.active
                ? "border-emerald-400/70 bg-emerald-500/20 text-emerald-200"
                : "border-[#1F2937] bg-[#0B101B] text-slate-300 hover:border-cyan-500/50 hover:text-cyan-200"
            }`}
          >
            {monitor.active ? "● Speech Clarity ON" : "○ Live Clarity Check"}
          </button>

          <button
            type="button"
            onClick={toggleParamedicSpeech}
            disabled={!paramedicSpeech.supported}
            className={`rounded-md border px-2.5 py-1 font-mono text-[11px] font-bold uppercase transition disabled:opacity-45 ${
              paramedicSpeech.listening
                ? "border-rose-400 bg-rose-600 text-white"
                : "border-cyan-500/45 bg-cyan-500/10 text-cyan-200 hover:bg-cyan-500/20"
            }`}
          >
            {paramedicSpeech.listening ? "■ Stop Vitals" : "🎙 Dictate Vitals"}
          </button>
        </div>
      </div>

      {/* Low Speech-Band Clarity Fallback Banner */}
      {(vitals?.fallback_triggered || lowClarity) && (
        <div className="cz-glow-rose rounded-lg border border-rose-500/60 bg-rose-950/45 px-3.5 py-2.5 text-xs">
          <div className="font-mono font-bold text-rose-200">
            LOW SPEECH-BAND CLARITY ({clarityPct}% &lt; {thresholdPct}%) — Tap Visual Emergency Icons Below or Proceed with Kinematic Fallback
          </div>
          {vitals?.fallback_reason && (
            <p className="mt-1 text-[11px] leading-snug text-rose-200/85">{vitals.fallback_reason}</p>
          )}
        </div>
      )}

      {/* Always-Accessible 1-Tap Visual Emergency Icons (Loud Highway Mode) */}
      <div className="rounded-lg border border-cyan-500/30 bg-[#0B1324] p-3">
        <div className="mb-2 flex items-center justify-between gap-2">
          <span className="text-[11px] font-bold uppercase tracking-wider text-cyan-200">
            1-Tap Visual Emergency Icons (No Voice Required)
          </span>
          <button
            type="button"
            disabled={updating || selectedIcons.length === 0}
            onClick={() => onDispatchVisualIcons(selectedIcons, Number(effectiveClarity.toFixed(2)))}
            className="rounded-md bg-emerald-500 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-45"
          >
            Dispatch Visual Triage ({selectedIcons.length})
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {VISUAL_TRIAGE_ICONS.map((item) => {
            const active = selectedIcons.includes(item.id);
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => toggleIcon(item.id)}
                className={`flex flex-col items-start rounded-lg border px-2.5 py-2 text-left transition ${
                  active
                    ? "border-emerald-400 bg-emerald-500/20 text-emerald-100 shadow-[0_0_16px_rgba(16,185,129,0.22)]"
                    : "border-[#1F2937] bg-[#0E1628] text-slate-200 hover:border-cyan-400/50"
                }`}
              >
                <span className="text-base leading-none">{item.icon}</span>
                <span className="mt-1 text-xs font-bold leading-tight">{item.label}</span>
                <span className="text-[10px] text-slate-400">{item.sub}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Speech-Band Clarity Ratio Bar (300–3400 Hz vs Broadband) */}
      <div className="rounded-lg border border-[#1F2937] bg-[#0B101B] p-3">
        <div className="mb-1.5 flex items-center justify-between gap-2 font-mono text-[11px]">
          <span className="font-bold uppercase tracking-wider text-slate-300">
            {monitor.active
              ? "Web Audio AnalyserNode · Speech-Band Clarity (300–3400 Hz)"
              : "Speech-Band Clarity Check (300–3400 Hz Ratio)"}
          </span>
          <span className={`tabular text-sm font-extrabold ${lowClarity ? "text-rose-400" : clarityPct < 55 ? "text-amber-300" : "text-emerald-400"}`}>
            {clarityPct}%
          </span>
        </div>

        <div className="relative h-3 w-full overflow-hidden rounded-md bg-[#111827] ring-1 ring-inset ring-[#1F2937]">
          <div
            className={`h-full transition-all duration-75 ${
              lowClarity
                ? "bg-gradient-to-r from-rose-600 to-rose-400"
                : clarityPct < 55
                  ? "bg-gradient-to-r from-amber-500 to-amber-300"
                  : "bg-gradient-to-r from-cyan-500 to-emerald-400"
            }`}
            style={{ width: `${clarityPct}%` }}
          />
          <div
            title="35% Speech-Band Clarity Threshold"
            className="absolute bottom-0 top-0 w-0.5 bg-rose-400 shadow-[0_0_8px_#F43F5E]"
            style={{ left: `${thresholdPct}%` }}
          />
        </div>

        <div className="mt-2 flex items-center justify-between gap-3">
          {!monitor.active ? (
            <input
              type="range"
              aria-label="Simulated speech-band clarity ratio"
              className="cz-range flex-1"
              min={0.05}
              max={0.98}
              step={0.01}
              value={manualClarity}
              onChange={(e) => onManualClarityChange(Number(e.target.value))}
              style={{
                background: `linear-gradient(to right, #F43F5E 0%, #F43F5E ${thresholdPct}%, #10B981 ${thresholdPct}%, #10B981 100%)`,
              }}
            />
          ) : (
            <span className="text-[11px] text-emerald-300/85">
              Monitoring 300–3400 Hz speech energy vs. broadband noise — suggests 1-Tap Visual Icons if clarity drops below 35%.
            </span>
          )}
          <span className="tabular shrink-0 font-mono text-[11px] font-bold text-rose-400">
            {thresholdPct}% CLARITY GATE
          </span>
        </div>

        {monitor.error && <p className="mt-1 text-[11px] text-amber-300">{monitor.error}</p>}
      </div>

      {/* Bilingual Caller Transcript (ta-IN / en-IN) + Paramedic Voice Note */}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        <div className="flex flex-col gap-2 rounded-lg border border-[#1F2937] bg-[#0B101B] p-3">
          <div className="flex flex-wrap items-center justify-between gap-1.5">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-300">
              Caller Transcript
            </span>

            <div className="flex items-center rounded-md border border-[#1F2937] bg-[#090D16] p-0.5">
              {(
                [
                  ["Tamil", "Tamil (ta-IN)"],
                  ["English", "English (en-IN)"],
                ] as const
              ).map(([langOpt, label]) => (
                <button
                  key={langOpt}
                  type="button"
                  onClick={() => setCallerLang(langOpt)}
                  className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold transition ${
                    callerLang === langOpt
                      ? "bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-500/40"
                      : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={toggleCallerMic}
              disabled={!callerSpeech.supported || updating}
              className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-[10px] font-bold uppercase transition disabled:cursor-not-allowed disabled:opacity-45 ${
                callerSpeech.listening
                  ? "border-rose-400 bg-rose-600 text-white"
                  : "border-emerald-500/50 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25"
              }`}
            >
              <span>{callerSpeech.listening ? "■ Stop Call" : "🎙 Record Call"}</span>
            </button>

            <button
              type="button"
              onClick={handleInsertSample}
              className="rounded-md border border-[#1F2937] bg-[#111827] px-2.5 py-1 font-mono text-[10px] font-semibold text-slate-300 transition hover:border-cyan-500/40 hover:text-cyan-200"
            >
              1-Click Sample
            </button>

            {callerSpeech.listening && (
              <Pill tone="rose" dot pulse>
                Listening ({callerLang === "Tamil" ? "ta-IN" : "en-IN"})…
              </Pill>
            )}
          </div>

          {!callerSpeech.supported && (
            <p className="rounded border border-amber-500/35 bg-amber-500/10 px-2 py-1 text-[10px] text-amber-200">
              {state.demo_offline
                ? "Voice input needs internet and is off in offline mode."
                : "Voice input is not available in this browser. Use Chrome or Edge."}{" "}
              The visual icons and the sample still work.
            </p>
          )}
          {callerSpeech.error && <p className="text-[10px] text-amber-300">{callerSpeech.error}</p>}

          <textarea
            rows={3}
            value={displayedCallerValue}
            onChange={(e) => setCallerText(e.target.value)}
            placeholder={
              callerLang === "Tamil"
                ? "தமிழில் பேசவும் அல்லது 1-Tap Visual Icons பயன்படுத்தவும்..."
                : "Speak emergency report in English or tap Visual Emergency Icons..."
            }
            className="w-full rounded-md border border-[#1F2937] bg-[#111827] px-2.5 py-2 text-xs leading-relaxed text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />

          <div className="flex items-center justify-between gap-2">
            <span className="tabular font-mono text-[10px] text-slate-500">
              Speech clarity: {clarityPct}%
            </span>
            <button
              type="button"
              disabled={updating || !callerText.trim()}
              onClick={() => onDispatchCallerCall(callerText.trim(), callerLang, Number(effectiveClarity.toFixed(2)))}
              className="rounded-md bg-cyan-500 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-45"
            >
              Dispatch Call
            </button>
          </div>
        </div>

        <div className="flex flex-col gap-2 rounded-lg border border-[#1F2937] bg-[#0B101B] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-300">
              Paramedic Voice Note (en-IN)
            </span>
            {paramedicSpeech.interim && (
              <span className="font-mono text-[10px] italic text-cyan-300">“{paramedicSpeech.interim}”</span>
            )}
          </div>
          <textarea
            rows={4}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder='Dictate or edit: "Male ~28, GCS 8, severe head bleed, BP 88/54"'
            className="w-full flex-1 rounded-md border border-[#1F2937] bg-[#111827] px-2.5 py-2 font-mono text-xs text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
          {paramedicSpeech.error && <p className="text-[10px] text-amber-300">{paramedicSpeech.error}</p>}
          <div className="flex items-center justify-between gap-2">
            <span className="tabular font-mono text-[10px] text-slate-500">
              Speech clarity: {clarityPct}%
            </span>
            <button
              type="button"
              disabled={updating || !state.incident_active || !note.trim()}
              onClick={() => onUpdateVitals(note, Number(effectiveClarity.toFixed(2)))}
              className="flex items-center gap-1.5 rounded-md bg-emerald-500 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-45"
            >
              {updating && <span className="h-2.5 w-2.5 animate-spin rounded-full border-2 border-slate-950 border-t-transparent" />}
              Update Vitals
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
