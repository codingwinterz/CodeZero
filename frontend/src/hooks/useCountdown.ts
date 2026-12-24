import { useEffect, useState } from "react";

/** Ticks a server-supplied number of seconds down to zero between heartbeats. Null means no ETA. */
export function useCountdown(serverSeconds: number | null | undefined): number | null {
  const [seconds, setSeconds] = useState<number | null>(serverSeconds ?? null);

  useEffect(() => {
    setSeconds(serverSeconds ?? null);
    if (serverSeconds == null) return;
    const id = window.setInterval(() => setSeconds((s) => (s == null ? null : Math.max(0, s - 1))), 1000);
    return () => window.clearInterval(id);
  }, [serverSeconds]);

  return seconds;
}
