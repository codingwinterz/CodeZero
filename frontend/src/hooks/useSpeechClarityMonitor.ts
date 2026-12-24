import { useCallback, useEffect, useRef, useState } from "react";

export const SPEECH_CLARITY_THRESHOLD = 0.35;

/**
 * Lightweight Web Audio API Speech-Band Clarity Check using AnalyserNode.
 * Computes the relative energy ratio of the human speech band (300–3400 Hz)
 * against broadband microphone energy (0.0–1.0). No uncalibrated dB SPL claims.
 */
export function useSpeechClarityMonitor() {
  const [active, setActive] = useState(false);
  const [liveClarity, setLiveClarity] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const lastSampleRef = useRef<number>(0);

  const stop = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (ctxRef.current) {
      void ctxRef.current.close();
      ctxRef.current = null;
    }
    setActive(false);
    setLiveClarity(null);
  }, []);

  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Web Audio microphone capture unavailable in this browser.");
      return;
    }
    stop();
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.72;
      source.connect(analyser);

      streamRef.current = stream;
      ctxRef.current = ctx;
      setActive(true);

      const bins = new Uint8Array(analyser.frequencyBinCount);
      const nyquist = ctx.sampleRate / 2;
      const hzPerBin = nyquist / analyser.frequencyBinCount;
      const speechLowBin = Math.max(1, Math.floor(300 / hzPerBin));
      const speechHighBin = Math.min(analyser.frequencyBinCount - 1, Math.ceil(3400 / hzPerBin));

      const sample = (now: number) => {
        if (now - lastSampleRef.current >= 75) {
          lastSampleRef.current = now;
          analyser.getByteFrequencyData(bins);
          let speechEnergy = 0;
          let totalEnergy = 0;
          for (let i = 1; i < bins.length; i += 1) {
            const v = bins[i] * bins[i];
            totalEnergy += v;
            if (i >= speechLowBin && i <= speechHighBin) {
              speechEnergy += v;
            }
          }
          // When room is silent (totalEnergy near 0), report healthy clarity so quiet rooms don't false-trip
          const ratio = totalEnergy < 2500 ? 0.82 : speechEnergy / Math.max(totalEnergy, 1);
          setLiveClarity(Math.round(Math.min(1, Math.max(0, ratio)) * 100) / 100);
        }
        rafRef.current = requestAnimationFrame(sample);
      };
      rafRef.current = requestAnimationFrame(sample);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Microphone access denied.");
      stop();
    }
  }, [stop]);

  useEffect(() => () => stop(), [stop]);

  return { active, liveClarity, error, start, stop };
}
