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
