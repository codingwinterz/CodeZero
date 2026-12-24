import { useCallback, useEffect, useRef, useState } from "react";

// Minimal Web Speech API typings (not part of TypeScript's DOM lib).
interface SpeechRecognitionAlternativeLike {
  transcript: string;
}
interface SpeechRecognitionResultLike {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: SpeechRecognitionAlternativeLike;
}
interface SpeechRecognitionEventLike {
  readonly resultIndex: number;
  readonly results: { readonly length: number; [index: number]: SpeechRecognitionResultLike };
}
interface SpeechRecognitionErrorEventLike {
  readonly error: string;
}
interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getRecognitionCtor(): SpeechRecognitionCtor | null {
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/**
 * Speech recognisers write numbers the way people say them ("88 over 54",
 * "GCS of 8", "blood pressure"). The backend triage parser expects the
 * compact clinical shorthand ("BP 88/54", "GCS 8"), so normalise here.
 */
export function normaliseClinicalSpeech(text: string): string {
  return text
    .replace(/\bblood pressure\b/gi, "BP")
    .replace(/\bg\.?\s?c\.?\s?s\.?\b/gi, "GCS")
    .replace(/\bglasgow(?: coma)?(?: scale)?\b/gi, "GCS")
    .replace(/\b(GCS|BP)\s+(?:is|of|was|at)\s+/gi, "$1 ")
    .replace(/(\d{2,3})\s*(?:over|by|upon|slash)\s*(\d{2,3})/gi, "$1/$2")
    .replace(/(\d{2,3})\s+\/\s+(\d{2,3})/g, "$1/$2")
    .replace(/\b(male|female)\s+(?:aged?\s+|about\s+|around\s+)(\d{1,2})\b/gi, "$1 ~$2")
    .replace(/\s{2,}/g, " ")
    .trim();
}

export interface SpeechRecognitionOptions {
  continuous?: boolean;
  normalizeClinical?: boolean;
  /** Browser speech recognition sends audio to a cloud service, so offline mode turns it off. */
  enabled?: boolean;
}

export function useSpeechRecognition(lang: string, options: SpeechRecognitionOptions = {}) {
  const { continuous = true, normalizeClinical = true, enabled = true } = options;

  const [available] = useState(() => getRecognitionCtor() !== null);
  const supported = available && enabled;
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const onFinalRef = useRef<(text: string) => void>(() => {});
  const onSessionEndRef = useRef<((finalText: string) => void) | undefined>(undefined);
  const accumulatedRef = useRef<string>("");

  const stop = useCallback(() => {
    recognitionRef.current?.stop();
  }, []);

  const start = useCallback(
    (
      onFinal: (text: string) => void,
      onSessionEnd?: (finalText: string) => void,
      overrideLang?: string,
    ) => {
      const Ctor = getRecognitionCtor();
      if (!Ctor) {
        setError("Browser SpeechRecognition unavailable (use Chrome/Edge) — manual editing & 1-Click Sample remain active.");
        return;
      }
      recognitionRef.current?.abort();
      onFinalRef.current = onFinal;
      onSessionEndRef.current = onSessionEnd;
      accumulatedRef.current = "";

      const recognition = new Ctor();
      recognition.lang = overrideLang ?? lang;
      recognition.continuous = continuous;
      recognition.interimResults = true;

      recognition.onresult = (event) => {
        let interimText = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i];
          const raw = result[0]?.transcript ?? "";
          if (result.isFinal) {
            const clean = normalizeClinical ? normaliseClinicalSpeech(raw) : raw.trim();
            if (clean) {
              accumulatedRef.current = accumulatedRef.current
                ? `${accumulatedRef.current} ${clean}`
                : clean;
              onFinalRef.current(clean);
            }
          } else {
            interimText += raw;
          }
        }
        setInterim(interimText);
      };

      recognition.onerror = (event) => {
        setError(
          event.error === "not-allowed"
            ? "Microphone permission denied."
            : event.error === "no-speech"
              ? "No speech detected — try speaking closer to the mic or use 1-Click Sample."
              : event.error === "network"
                ? "Speech service unreachable (browser speech recognition needs internet)."
                : `Speech recognition error: ${event.error}`,
        );
      };

      recognition.onend = () => {
        setListening(false);
        setInterim("");
        const finalTranscript = accumulatedRef.current.trim();
        accumulatedRef.current = "";
        if (onSessionEndRef.current) {
          onSessionEndRef.current(finalTranscript);
        }
      };

      setError(null);
      recognitionRef.current = recognition;
      try {
        recognition.start();
        setListening(true);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not start microphone.");
      }
    },
    [lang, continuous, normalizeClinical],
  );

  useEffect(() => () => recognitionRef.current?.abort(), []);

  return { supported, listening, interim, error, start, stop };
}
