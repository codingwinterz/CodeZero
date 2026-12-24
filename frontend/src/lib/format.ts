import type { ISSRiskTier, TPLLevel } from "../types";

const IST_FORMAT = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

export function formatIST(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : `${IST_FORMAT.format(d)} IST`;
}

export function formatGps(lat: number | null | undefined, lon: number | null | undefined): string {
  if (lat == null || lon == null) return "—";
  return `${lat.toFixed(5)}° N, ${lon.toFixed(5)}° E`;
}

export function shortHash(hash: string, head = 12, tail = 8): string {
  return hash.length <= head + tail ? hash : `${hash.slice(0, head)}…${hash.slice(-tail)}`;
}

export function formatCountdown(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function tplShort(level: TPLLevel): "TPL-1" | "TPL-2" | "PHC" | "Unverified" {
  if (level.startsWith("TPL-1")) return "TPL-1";
  if (level.startsWith("TPL-2")) return "TPL-2";
  return level === "Unverified" ? "Unverified" : "PHC";
}

export const TIER_TONE: Record<ISSRiskTier, Tone> = {
  CRITICAL: "rose",
  HIGH: "amber",
  MODERATE: "cyan",
  LOW: "emerald",
};

export type Tone = "emerald" | "amber" | "rose" | "cyan" | "slate" | "violet";

export function clarityTone(ratio: number): Tone {
  if (ratio < 0.35) return "rose";
  if (ratio < 0.55) return "amber";
  return "emerald";
}
