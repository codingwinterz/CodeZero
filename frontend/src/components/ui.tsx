import type { ReactNode } from "react";
import type { Tone } from "../lib/format";

const PILL_TONES: Record<Tone, string> = {
  emerald: "bg-emerald-500/15 text-emerald-300 ring-emerald-400/40",
  amber: "bg-amber-500/15 text-amber-300 ring-amber-400/40",
  rose: "bg-rose-500/15 text-rose-300 ring-rose-400/50",
  cyan: "bg-cyan-500/15 text-cyan-300 ring-cyan-400/40",
  violet: "bg-violet-500/15 text-violet-300 ring-violet-400/40",
  slate: "bg-slate-700/40 text-slate-300 ring-slate-500/40",
};

const DOT_TONES: Record<Tone, string> = {
  emerald: "bg-emerald-400",
  amber: "bg-amber-400",
  rose: "bg-rose-400",
  cyan: "bg-cyan-400",
  violet: "bg-violet-400",
  slate: "bg-slate-400",
};

export function Pill({
  tone = "slate",
  children,
  dot = false,
  pulse = false,
  className = "",
  title,
}: {
  tone?: Tone;
  children: ReactNode;
  dot?: boolean;
  pulse?: boolean;
  className?: string;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ring-1 ring-inset ${PILL_TONES[tone]} ${pulse ? "animate-pulse" : ""} ${className}`}
    >
      {dot && (
        <span className="relative flex h-2 w-2">
          {pulse && <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-75 ${DOT_TONES[tone]}`} />}
          <span className={`relative inline-flex h-2 w-2 rounded-full ${DOT_TONES[tone]}`} />
        </span>
      )}
      {children}
    </span>
  );
}

const QUADRANT_ACCENTS: Record<Tone, string> = {
  emerald: "border-t-emerald-500",
  amber: "border-t-amber-500",
  rose: "border-t-rose-500",
  cyan: "border-t-cyan-500",
  violet: "border-t-violet-500",
  slate: "border-t-slate-500",
};

export function Quadrant({
  index,
  title,
  subtitle,
  accent,
  right,
  flashKey,
  children,
}: {
  index: number;
  title: string;
  subtitle: string;
  accent: Tone;
  right?: ReactNode;
  flashKey?: string | null;
  children: ReactNode;
}) {
  return (
    <section
      aria-label={title}
      className={`flex min-h-0 flex-col overflow-hidden rounded-xl border border-slate-800 border-t-2 bg-slate-900 ${QUADRANT_ACCENTS[accent]}`}
    >
      <header className="flex shrink-0 items-center justify-between gap-3 border-b border-slate-800 px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-slate-800 font-mono text-sm font-bold text-slate-200">
            Q{index}
          </span>
          <div className="min-w-0">
            <h2 className="truncate text-sm font-bold uppercase tracking-wider text-slate-100">{title}</h2>
            <p className="truncate text-[11px] text-slate-400">{subtitle}</p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">{right}</div>
      </header>
      <div key={flashKey ?? "idle"} className={`cz-scroll min-h-0 flex-1 overflow-y-auto p-4 ${flashKey ? "cz-flash" : ""}`}>
        {children}
      </div>
    </section>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-slate-800 bg-slate-950/60 p-3 ${className}`}>{children}</div>;
}

export function SectionLabel({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-2 flex items-center justify-between gap-2">
      <h3 className="text-[11px] font-bold uppercase tracking-[0.14em] text-slate-400">{children}</h3>
      {right}
    </div>
  );
}

export function Field({
  label,
  value,
  mono = false,
  tone,
}: {
  label: string;
  value: ReactNode;
  mono?: boolean;
  tone?: Tone;
}) {
  const toneText: Record<Tone, string> = {
    emerald: "text-emerald-300",
    amber: "text-amber-300",
    rose: "text-rose-300",
    cyan: "text-cyan-300",
    violet: "text-violet-300",
    slate: "text-slate-100",
  };
  return (
    <div className="min-w-0">
      <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
      <div className={`mt-0.5 break-words text-sm font-semibold ${mono ? "font-mono" : ""} ${toneText[tone ?? "slate"]}`}>
        {value}
      </div>
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex h-full min-h-32 flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-slate-800 p-6 text-center">
      <span className="font-mono text-xs uppercase tracking-widest text-slate-500">Standby</span>
      <p className="max-w-xs text-sm text-slate-400">{message}</p>
    </div>
  );
}

export function CapabilityBadge({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide ring-1 ring-inset ${
        ok ? "bg-emerald-500/10 text-emerald-300 ring-emerald-500/30" : "bg-rose-500/10 text-rose-300/90 ring-rose-500/30 line-through decoration-rose-400/60"
      }`}
    >
      <span aria-hidden>{ok ? "✓" : "✕"}</span>
      {label}
    </span>
  );
}
