import { useEffect, useRef, useState } from "react";
import { resolveWsUrl } from "../api";
import { isCodeZeroState, isHeartbeatFrame, type CodeZeroState, type HeartbeatFrame } from "../types";

export type WsStatus = "CONNECTING" | "CONNECTED" | "RECONNECTING";

const PING_INTERVAL_MS = 20_000;
const MAX_BACKOFF_MS = 8_000;

export function useCodeZeroSocket(
  onState: (state: CodeZeroState) => void,
  onHeartbeat?: (frame: HeartbeatFrame) => void,
) {
  const [status, setStatus] = useState<WsStatus>("CONNECTING");
  const [lastMessageAt, setLastMessageAt] = useState<number | null>(null);
  const onStateRef = useRef(onState);
  const onHeartbeatRef = useRef(onHeartbeat);
  onStateRef.current = onState;
  onHeartbeatRef.current = onHeartbeat;

  useEffect(() => {
    let socket: WebSocket | null = null;
    let reconnectTimer: number | undefined;
    let pingTimer: number | undefined;
    let attempt = 0;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      socket = new WebSocket(resolveWsUrl());

      socket.onopen = () => {
        attempt = 0;
        setStatus("CONNECTED");
        pingTimer = window.setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) socket.send("ping");
        }, PING_INTERVAL_MS);
      };

      socket.onmessage = (event) => {
        setLastMessageAt(Date.now());
        try {
          const parsed: unknown = JSON.parse(event.data as string);
          if (isHeartbeatFrame(parsed)) {
            onHeartbeatRef.current?.(parsed);
          } else if (isCodeZeroState(parsed)) {
            onStateRef.current(parsed);
          }
        } catch {
          /* ignore malformed frames */
        }
      };

      socket.onclose = () => {
        window.clearInterval(pingTimer);
        if (disposed) return;
        setStatus("RECONNECTING");
        const delay = Math.min(MAX_BACKOFF_MS, 500 * 2 ** attempt);
        attempt += 1;
        reconnectTimer = window.setTimeout(connect, delay);
      };

      socket.onerror = () => socket?.close();
    };

    // StrictMode mounts, unmounts and mounts again in dev. Waiting one tick means the first mount never opens a socket.
    reconnectTimer = window.setTimeout(connect, 0);
    return () => {
      disposed = true;
      window.clearTimeout(reconnectTimer);
      window.clearInterval(pingTimer);
      socket?.close();
    };
  }, []);

  return { status, lastMessageAt };
}
