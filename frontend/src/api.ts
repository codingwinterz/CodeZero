import type {
  BenchmarkPayload,
  CodeZeroState,
  CorridorId,
  CrashTriggerRequest,
  GeoSearchResult,
  IncidentSummary,
  StatusStage,
} from "./types";

export const API_BASE: string = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";

export function resolveWsUrl(): string {
  const explicit = import.meta.env.VITE_WS_URL as string | undefined;
  if (explicit) return explicit;
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws`;
}

export const SCENARIOS = [
  { key: "SCENARIO_1_NH48_TWO_WHEELER", label: "NH-48 Bypass", fullLabel: "1. NH-48 Bypass (TPL-1 Routing)", accent: "emerald" },
  { key: "SCENARIO_2_NH16_TRUCK_ENTRAPMENT", label: "NH-16 VEERA", fullLabel: "2. NH-16 Truck Entrapment (VEERA)", accent: "amber" },
  { key: "SCENARIO_3_HIGH_NOISE_FAILURE_FALLBACK", label: "Low Clarity Fallback", fullLabel: "3. Low Speech Clarity (1-Tap Visual Fallback)", accent: "rose" },
] as const;

export type ScenarioKey = (typeof SCENARIOS)[number]["key"];

export const CORRIDOR_DEFAULTS: Record<CorridorId, { lat: number; lon: number; km: string; language: string }> = {
  "NH-48_CHENNAI": { lat: 12.9675, lon: 79.9419, km: "NH-48 KM 38.4, Sriperumbudur Flyover Approach", language: "Tamil" },
  "NH-16_ODISHA": { lat: 20.1825, lon: 85.6164, km: "NH-16 KM 27.8, Khordha Bypass Blackspot", language: "Odia" },
};

export function inferCorridorFromLatLon(lat: number, lon: number): CorridorId {
  const distNh48 = Math.hypot(lat - 12.97, lon - 79.95);
  const distNh16 = Math.hypot(lat - 20.20, lon - 85.68);
  return distNh16 < distNh48 ? "NH-16_ODISHA" : "NH-48_CHENNAI";
}

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "ApiError";
  }
}

export interface TimedResult<T> {
  data: T;
  roundTripMs: number;
}

async function request<T>(path: string, init?: RequestInit): Promise<TimedResult<T>> {
  const t0 = performance.now();
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError("Backend unreachable — is uvicorn running on http://localhost:8000?");
  }
  const roundTripMs = performance.now() - t0;
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(`Request failed: ${detail}`, res.status);
  }
  return { data: (await res.json()) as T, roundTripMs };
}

export const api = {
  state: () => request<CodeZeroState>("/api/state"),
  incidents: (limit = 50) => request<IncidentSummary[]>(`/api/incidents?limit=${limit}`),
  getIncident: (incidentId: string, activate = true) =>
    request<CodeZeroState>(`/api/incidents/${encodeURIComponent(incidentId)}?activate=${activate ? "true" : "false"}`),
  updateStage: (incidentId: string, status_stage: StatusStage) =>
    request<CodeZeroState>(`/api/incidents/${encodeURIComponent(incidentId)}/stage`, {
      method: "PATCH",
      body: JSON.stringify({ status_stage }),
    }),
  setBayLock: (incidentId: string, locked: boolean) =>
    request<CodeZeroState>(`/api/incidents/${encodeURIComponent(incidentId)}/bay-lock`, {
      method: "POST",
      body: JSON.stringify({ locked }),
    }),
  resetDemo: () => request<CodeZeroState>("/api/demo/reset", { method: "POST" }),
  benchmarks: () => request<BenchmarkPayload>("/api/benchmarks"),
  geoSearch: (q: string) => request<GeoSearchResult>(`/api/geo/search?q=${encodeURIComponent(q)}`),
  triggerScenario: (key: string) =>
    request<CodeZeroState>(`/api/crash/scenario/${encodeURIComponent(key)}`, { method: "POST" }),
  triggerCrash: (payload: CrashTriggerRequest) =>
    request<CodeZeroState>("/api/crash/trigger", { method: "POST", body: JSON.stringify(payload) }),
};
