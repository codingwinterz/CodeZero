import { useEffect } from "react";
import type { CodeZeroState } from "../types";
import { BystanderPhone, ErWallBoard } from "./StakeholderViews";

/** Shows the phone and wall-board side by side, for demos on a single screen. */
export function BystanderERMirrorModal({
  open,
  onClose,
  state,
  busy,
  onSetBayLock,
}: {
  open: boolean;
  onClose: () => void;
  state: CodeZeroState;
  busy: boolean;
  onSetBayLock: (locked: boolean) => void;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[2100] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Bystander and ER views"
    >
      <button type="button" aria-label="Close" className="absolute inset-0 bg-[#04070D]/80" onClick={onClose} />
      <div className="relative flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-[#1F2937] bg-[#0B101B] shadow-2xl">
        <div className="flex shrink-0 items-center justify-between gap-3 border-b border-[#1F2937] bg-[#090D16] px-5 py-3.5">
          <h2 className="text-sm font-extrabold text-slate-100">Bystander phone and ER wall-board</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#1F2937] bg-[#111827] px-3 py-1.5 text-xs font-bold text-slate-300 hover:text-white"
          >
            Close (Esc)
          </button>
        </div>
        <div className="cz-scroll grid flex-1 grid-cols-1 items-start gap-6 overflow-y-auto p-5 lg:grid-cols-12">
          <div className="mx-auto w-full max-w-[375px] rounded-[28px] border-[6px] border-slate-800 bg-[#090D16] p-3.5 lg:col-span-5">
            <BystanderPhone state={state} />
          </div>
          <div className="rounded-2xl border border-[#1F2937] bg-[#111827] p-5 lg:col-span-7">
            <ErWallBoard state={state} busy={busy} onSetBayLock={onSetBayLock} />
          </div>
        </div>
      </div>
    </div>
  );
}
