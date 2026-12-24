import { useState } from "react";
import { api, ApiError } from "../api";
import { useLiveState } from "../hooks/useLiveState";
import { BystanderPhone, ErWallBoard } from "./StakeholderViews";

/** Full-page phone view (/bystander) or ER wall-board (/er), fed by the same socket as the console. */
export function StandaloneView({ view }: { view: "bystander" | "er" }) {
  const { state, setState, status } = useLiveState();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const setBayLock = async (locked: boolean) => {
    if (!state.incident_id) return;
    setBusy(true);
    setError(null);
    try {
      setState((await api.setBayLock(state.incident_id, locked)).data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update the bay. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const connected = status === "CONNECTED";
  return (
    <main className={`mx-auto min-h-screen p-4 ${view === "er" ? "max-w-5xl" : "max-w-md"}`}>
      <header className="mb-3 flex items-center justify-between gap-2">
        <h1 className="text-base font-bold text-white">{view === "er" ? "ER wall-board" : "CodeZero: help is coming"}</h1>
        <span role="status" className={`text-xs font-semibold ${connected ? "text-emerald-300" : "text-amber-300"}`}>
          {connected ? "Connected" : "Reconnecting..."}
        </span>
      </header>
      {error && <p role="alert" className="mb-3 rounded-lg bg-rose-500/15 px-3 py-2 text-sm text-rose-100">{error}</p>}
      {view === "er" ? (
        <ErWallBoard state={state} busy={busy} onSetBayLock={(locked) => void setBayLock(locked)} />
      ) : (
        <BystanderPhone state={state} />
      )}
    </main>
  );
}
