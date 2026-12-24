import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { EMPTY_STATE, type CodeZeroState, type HeartbeatFrame } from "../types";
import { useCodeZeroSocket } from "./useCodeZeroSocket";

/** Live incident state for a single-purpose screen such as /bystander or /er. */
export function useLiveState() {
  const [state, setState] = useState<CodeZeroState>(EMPTY_STATE);
  const onHeartbeat = useCallback((frame: HeartbeatFrame) => {
    setState((prev) => applyHeartbeat(prev, frame));
  }, []);
  const { status } = useCodeZeroSocket(setState, onHeartbeat);

  useEffect(() => {
    api.state().then(({ data }) => setState(data)).catch(() => {});
  }, []);

  return { state, setState, status };
}

export function applyHeartbeat(state: CodeZeroState, frame: HeartbeatFrame): CodeZeroState {
  if (state.incident_id !== frame.active_incident_id) return state;
  return {
    ...state,
    live_scene_eta_seconds: frame.live_scene_eta_seconds,
    live_eta_seconds: frame.live_eta_seconds,
  };
}
