import { useCallback, useEffect, useState } from "react";
import { api, ApiError, CORRIDOR_DEFAULTS, inferCorridorFromLatLon, type ScenarioKey } from "./api";
import { BystanderERMirrorModal } from "./components/BystanderERMirrorModal";
import { CommandHeader } from "./components/CommandHeader";
import { CorridorMap } from "./components/CorridorMap";
import { CustomSimulator } from "./components/CustomSimulator";
import { HospitalScoringTable } from "./components/HospitalScoringTable";
import { LeftNavAndQueue, type NavTab } from "./components/LeftNavAndQueue";
import { RightInspector } from "./components/RightInspector";
import { BenchmarkMetricsView, EdarLedgerView } from "./components/SecondaryViews";
import { ToastProvider, useToast } from "./components/Toast";
import { Pill } from "./components/ui";
import { VoiceAudioConsole, type CallerLangOption } from "./components/VoiceAudioConsole";
import { SPEECH_CLARITY_THRESHOLD, useSpeechClarityMonitor } from "./hooks/useSpeechClarityMonitor";
import { useCodeZeroSocket } from "./hooks/useCodeZeroSocket";
import { formatGps, formatIST, TIER_TONE, tplShort } from "./lib/format";
import {
  EMPTY_STATE,
  type CodeZeroState,
  type CrashTriggerRequest,
  type HeartbeatFrame,
  type HospitalHeartbeat,
  type IncidentSummary,
  type StatusStage,
} from "./types";

type CenterTab = "routing" | "voice" | "edar";

function CenterEdarPacketView({
  state,
  updatingStage,
  onApprove,
}: {
  state: CodeZeroState;
  updatingStage: boolean;
  onApprove: () => void;
}) {
  const edar = state.edar_police_report;
  if (!state.incident_active || !edar) {
    return (
      <div className="rounded-lg border border-dashed border-[#1F2937] p-6 text-center text-xs text-slate-500">
        Trigger a scenario or search any Indian location to auto-compile the 18-field iRAD / eDAR digital police packet.
      </div>
    );
  }

  const filed = state.status_stage === "EDAR_SUBMITTED";
  const fields: [string, string][] = [
    ["eDAR Case ID", edar.edar_case_id],
    ["Timestamp (IST)", formatIST(edar.incident_timestamp_ist)],
    ["State & Jurisdiction", `${edar.state_code} · ${edar.police_station_jurisdiction}`],
    ["Highway & KM Marker", `${edar.corridor_highway_code} — ${edar.highway_km_marker}`],
    ["GPS Pin", formatGps(edar.gps_latitude, edar.gps_longitude)],
    ["Vehicle & Impact", `${edar.vehicle_involvement_type} · ${edar.impact_telemetry_peak_g.toFixed(1)}G`],
    ["Collision Mechanism", edar.collision_mechanism],
    ["Injury Severity", edar.injury_severity_classification],
    ["Receiving Trauma Centre", edar.receiving_trauma_centre],
    ["Good Samaritan Ref", edar.good_samaritan_certificate_ref],
    ["Sanjaya Blackspot", `${edar.sanjaya_blackspot_id} (${edar.sanjaya_blackspot_flag ? "FLAGGED" : "CLEAR"})`],
    ["Extrication & Sync", `Extrication: ${edar.extrication_and_rescue_flag ? "YES" : "NO"} · ${edar.irad_sync_status}`],
  ];

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
            iRAD / eDAR &amp; Sanjaya Packet
          </h3>
          <Pill tone="emerald" title="Engineering assumption: 18/18 iRAD/eDAR fields auto-populated from live dispatch">
            ~40 min est. manual entry saved ({edar.populated_field_count}/18 fields auto-populated)
          </Pill>
          {edar.sanjaya_blackspot_flag && (
            <Pill tone="rose" dot>
              BLACKSPOT
            </Pill>
          )}
        </div>
        <button
          type="button"
          disabled={updatingStage || filed}
          onClick={onApprove}
          className={`rounded-md px-3 py-1 text-xs font-bold uppercase tracking-wider transition ${
            filed
              ? "border border-emerald-500/50 bg-emerald-500/20 text-emerald-200"
              : "bg-cyan-500 text-slate-950 hover:bg-cyan-400"
          }`}
        >
          {filed ? "✓ Filed in SQLite & CCTNS" : "Approve & File eDAR"}
        </button>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {fields.map(([label, val]) => (
          <div key={label} className="rounded-lg border border-[#1F2937] bg-[#0B101B] px-3 py-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
            <div className="mt-0.5 break-words text-xs font-medium text-slate-100">{val}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function OperationsWorkbench() {
  const [state, setState] = useState<CodeZeroState>(EMPTY_STATE);
  const [incidents, setIncidents] = useState<IncidentSummary[]>([]);
  const [heartbeats, setHeartbeats] = useState<Record<string, HospitalHeartbeat>>({});
  const [lastHeartbeatIst, setLastHeartbeatIst] = useState<string | null>(null);
  const [liveEtaSeconds, setLiveEtaSeconds] = useState<number | null>(null);
  const [latency, setLatency] = useState<{ value: number; source: "server" | "rtt" } | null>(null);

  const [activeTab, setActiveTab] = useState<NavTab>("workbench");
  const [centerTab, setCenterTab] = useState<CenterTab>("routing");
  // Default queue closed on initial load to free 272px of laptop workspace
  const [isQueueOpen, setIsQueueOpen] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(true);

  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [simulatorOpen, setSimulatorOpen] = useState(false);
  const [mirrorOpen, setMirrorOpen] = useState(false);

  const monitor = useSpeechClarityMonitor();
  const [manualClarity, setManualClarity] = useState<number>(0.82);
  const toast = useToast();

  useEffect(() => {
    if (state.crash_input?.speech_clarity_ratio != null) {
      setManualClarity(state.crash_input.speech_clarity_ratio);
    }
  }, [state.incident_id, state.crash_input?.speech_clarity_ratio]);

  // Keyboard shortcuts: '[' toggles Queue, ']' toggles ER & Legal Inspector
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "[") {
        e.preventDefault();
        setIsQueueOpen((prev) => !prev);
      } else if (e.key === "]") {
        e.preventDefault();
        setInspectorOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleTabChange = (tab: NavTab) => {
    setActiveTab(tab);
    if (tab === "edar" || tab === "benchmarks") {
      setInspectorOpen(false);
    } else if (tab === "workbench") {
      setInspectorOpen(true);
    }
  };

  const refreshQueue = useCallback(async () => {
    try {
      const { data } = await api.incidents(40);
      setIncidents(data);
    } catch {
      /* handled by WS reconnect indicator */
    }
  }, []);

  const applyState = useCallback((next: CodeZeroState, roundTripMs?: number) => {
    setState(next);
    if (typeof next.live_eta_seconds === "number") {
      setLiveEtaSeconds(next.live_eta_seconds);
    }
    if (typeof next.pipeline_latency_ms === "number") {
      setLatency({ value: next.pipeline_latency_ms, source: "server" });
    } else if (typeof roundTripMs === "number") {
      setLatency({ value: roundTripMs, source: "rtt" });
    }
  }, []);

  const handleHeartbeat = useCallback((frame: HeartbeatFrame) => {
    setLastHeartbeatIst(frame.timestamp_ist);
    setHeartbeats(frame.hospital_heartbeats ?? {});
    if (Array.isArray(frame.incidents)) {
      setIncidents(frame.incidents);
    }
    if (typeof frame.live_eta_seconds === "number") {
      setLiveEtaSeconds(frame.live_eta_seconds);
    }
  }, []);

  const { status: wsStatus } = useCodeZeroSocket(
    useCallback(
      (incoming) => {
        applyState(incoming);
        void refreshQueue();
      },
      [applyState, refreshQueue],
    ),
    handleHeartbeat,
  );

  useEffect(() => {
    let active = true;
    api
      .state()
      .then(({ data, roundTripMs }) => {
        if (active) applyState(data, data.incident_active ? roundTripMs : undefined);
      })
      .catch(() => {});
    void refreshQueue();
    return () => {
      active = false;
    };
  }, [applyState, refreshQueue]);

  const handleScenario = async (key: ScenarioKey) => {
    setBusyKey(key);
    try {
      const { data, roundTripMs } = await api.triggerScenario(key);
      applyState(data, roundTripMs);
      await refreshQueue();
      setActiveTab("workbench");
      setInspectorOpen(true);
      if (key === "SCENARIO_3_HIGH_NOISE_FAILURE_FALLBACK") {
        setCenterTab("voice");
      } else {
        setCenterTab("routing");
      }
      toast(`Dispatched ${key.replaceAll("_", " ")} (${data.incident_id}).`, "info");
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to trigger scenario.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleCustomSubmit = async (payload: CrashTriggerRequest) => {
    setBusyKey("CUSTOM");
    try {
      const { data, roundTripMs } = await api.triggerCrash(payload);
      applyState(data, roundTripMs);
      await refreshQueue();
      setSimulatorOpen(false);
      setActiveTab("workbench");
      setInspectorOpen(true);
      toast(`Dispatched ${data.incident_id} (${data.geo_source}).`, "success");
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to trigger custom crash.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleMapClick = async (lat: number, lon: number) => {
    setBusyKey("MAP_CLICK");
    const corridor = inferCorridorFromLatLon(lat, lon);
    const defaults = CORRIDOR_DEFAULTS[corridor];
    const payload: CrashTriggerRequest = {
      corridor_id: corridor,
      latitude: lat,
      longitude: lon,
      peak_g_force: 7.8,
      vehicle_type: "Two-Wheeler",
      rollover_detected: true,
      caller_language: defaults.language,
      caller_transcript: `Live map-pinned highway crash at ${lat.toFixed(4)}°N, ${lon.toFixed(4)}°E — rider down, severe head bleeding!`,
      paramedic_transcript: "Male ~30, GCS 8, severe head bleed, suspected femur fracture, BP 86/52",
      speech_clarity_ratio: 0.78,
      good_samaritan_name: "Highway Bystander (Map Pin)",
      good_samaritan_phone: null,
      highway_km_marker: null,
      weather_condition: "Live Telemetry",
      scenario_id: "MAP_CLICK",
    };
    try {
      const { data, roundTripMs } = await api.triggerCrash(payload);
      applyState(data, roundTripMs);
      await refreshQueue();
      toast(
        `Map crash pinned at ${data.resolved_road_name ?? `${lat.toFixed(3)}, ${lon.toFixed(3)}`} (${data.geo_source}).`,
        "success",
      );
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to dispatch map crash.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleSearchLocation = async (query: string) => {
    setBusyKey("MAP_CLICK");
    try {
      const { data: loc } = await api.geoSearch(query);
      const defaults = CORRIDOR_DEFAULTS[loc.corridor_id];
      const payload: CrashTriggerRequest = {
        corridor_id: loc.corridor_id,
        latitude: loc.latitude,
        longitude: loc.longitude,
        peak_g_force: 7.6,
        vehicle_type: "Two-Wheeler",
        rollover_detected: true,
        caller_language: defaults.language,
        caller_transcript: `Emergency crash reported near ${loc.display_name} — rider injured, severe bleeding!`,
        paramedic_transcript: "Male ~29, GCS 8, severe head bleed, suspected femur fracture, BP 86/52",
        speech_clarity_ratio: 0.78,
        good_samaritan_name: "Citizen Responder (Live Search)",
        good_samaritan_phone: null,
        highway_km_marker: loc.display_name,
        weather_condition: "Live Geolocation",
        scenario_id: "MAP_SEARCH",
      };
      const { data, roundTripMs } = await api.triggerCrash(payload);
      applyState(data, roundTripMs);
      await refreshQueue();
      setCenterTab("routing");
      toast(
        `Discovered ${data.hospital_candidates.length} hospitals near ${data.resolved_road_name ?? loc.display_name} (${data.geo_source}).`,
        "success",
      );
    } catch (err) {
      toast(err instanceof ApiError ? err.message : `Could not locate "${query}".`, "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleUpdateVitals = async (paramedicNote: string, speechClarityRatio: number) => {
    if (!state.crash_input) return;
    setBusyKey("VITALS");
    try {
      const updatedPayload: CrashTriggerRequest = {
        ...state.crash_input,
        paramedic_transcript: paramedicNote.trim(),
        speech_clarity_ratio: speechClarityRatio,
        visual_triage_icons: [],
        scenario_id: "LIVE_VITALS_UPDATE",
      };
      const { data, roundTripMs } = await api.triggerCrash(updatedPayload);
      applyState(data, roundTripMs);
      await refreshQueue();
      toast(`Vitals updated (clarity ${Math.round(speechClarityRatio * 100)}%) — ER Readiness refreshed.`, "success");
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to update vitals.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleDispatchVisualIcons = async (icons: string[], speechClarityRatio: number) => {
    setBusyKey("VITALS");
    const corridor = state.crash_input?.corridor_id ?? "NH-48_CHENNAI";
    const defaults = CORRIDOR_DEFAULTS[corridor];
    const payload: CrashTriggerRequest = state.crash_input
      ? {
          ...state.crash_input,
          speech_clarity_ratio: speechClarityRatio,
          visual_triage_icons: icons,
          scenario_id: "VISUAL_ICON_TRIAGE",
        }
      : {
          corridor_id: corridor,
          latitude: defaults.lat,
          longitude: defaults.lon,
          peak_g_force: 7.4,
          vehicle_type: "Two-Wheeler",
          rollover_detected: true,
          caller_language: defaults.language,
          caller_transcript: `1-Tap Visual Emergency Triage: ${icons.join(", ")}`,
          paramedic_transcript: null,
          speech_clarity_ratio: speechClarityRatio,
          visual_triage_icons: icons,
          good_samaritan_name: "Highway Bystander (1-Tap Visual)",
          good_samaritan_phone: null,
          highway_km_marker: defaults.km,
          weather_condition: "Loud Highway — 1-Tap Visual Mode",
          scenario_id: "VISUAL_ICON_TRIAGE",
        };
    try {
      const { data, roundTripMs } = await api.triggerCrash(payload);
      applyState(data, roundTripMs);
      await refreshQueue();
      setInspectorOpen(true);
      toast(`1-Tap Visual Triage dispatched (${icons.join(", ")}) — ER Readiness updated.`, "success");
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to dispatch visual triage.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleDispatchCallerCall = async (
    callerTranscript: string,
    callerLanguage: CallerLangOption,
    speechClarityRatio: number,
  ) => {
    setBusyKey("VITALS");
    const corridor = state.crash_input?.corridor_id ?? "NH-48_CHENNAI";
    const defaults = CORRIDOR_DEFAULTS[corridor];
    const payload: CrashTriggerRequest = state.crash_input
      ? {
          ...state.crash_input,
          caller_language: callerLanguage,
          caller_transcript: callerTranscript,
          speech_clarity_ratio: speechClarityRatio,
          visual_triage_icons: [],
          scenario_id: "LIVE_VOICE_CALL",
        }
      : {
          corridor_id: corridor,
          latitude: defaults.lat,
          longitude: defaults.lon,
          peak_g_force: 7.4,
          vehicle_type: "Two-Wheeler",
          rollover_detected: true,
          caller_language: callerLanguage,
          caller_transcript: callerTranscript,
          paramedic_transcript: null,
          speech_clarity_ratio: speechClarityRatio,
          visual_triage_icons: [],
          good_samaritan_name: "Live Voice Bystander",
          good_samaritan_phone: null,
          highway_km_marker: defaults.km,
          weather_condition: speechClarityRatio < SPEECH_CLARITY_THRESHOLD ? "Low Speech Clarity" : "Live Voice Intake",
          scenario_id: "LIVE_VOICE_CALL",
        };
    try {
      const { data, roundTripMs } = await api.triggerCrash(payload);
      applyState(data, roundTripMs);
      await refreshQueue();
      setInspectorOpen(true);
      toast(
        `${callerLanguage} bystander call dispatched (clarity ${Math.round(speechClarityRatio * 100)}%) — Sec 134A Receipt & TPL routing updated.`,
        "success",
      );
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to dispatch caller transcript.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleSelectIncident = async (incidentId: string) => {
    try {
      const { data } = await api.getIncident(incidentId, true);
      applyState(data);
      if (activeTab === "edar") {
        setActiveTab("workbench");
        setInspectorOpen(true);
      }
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to load incident.", "error");
    }
  };

  const handleStageChange = async (incidentId: string, stage: StatusStage) => {
    setBusyKey("STAGE");
    try {
      const { data } = await api.updateStage(incidentId, stage);
      if (state.incident_id === incidentId) {
        applyState(data);
      }
      await refreshQueue();
      toast(
        stage === "EDAR_SUBMITTED"
          ? `eDAR packet approved & persisted as EDAR_SUBMITTED in SQLite.`
          : `Incident stage updated to ${stage}.`,
        "success",
      );
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to update incident stage.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const effectiveClarity = monitor.active && monitor.liveClarity !== null ? monitor.liveClarity : manualClarity;
  const clarityPct = Math.round(Math.min(100, Math.max(0, effectiveClarity * 100)));
  const lowClarity = effectiveClarity < SPEECH_CLARITY_THRESHOLD || !!state.paramedic_vitals?.fallback_triggered;
  const layoutKey = `${activeTab}-${isQueueOpen}-${inspectorOpen}`;
  const bypassedHospital = state.hospital_candidates.find((h) => h.status === "REJECTED") ?? null;
  const selectedHospital = state.selected_hospital;

  return (
    <div className="flex min-h-screen flex-col bg-[#090F1D] text-slate-100 lg:h-screen lg:overflow-hidden">
      <CommandHeader
        state={state}
        wsStatus={wsStatus}
        latency={latency}
        busyKey={busyKey}
        queueOpen={isQueueOpen}
        inspectorOpen={inspectorOpen}
        onToggleQueue={() => setIsQueueOpen((prev) => !prev)}
        onToggleInspector={() => setInspectorOpen((prev) => !prev)}
        onScenario={handleScenario}
        onOpenMirror={() => setMirrorOpen(true)}
        onOpenSimulator={() => setSimulatorOpen(true)}
      />

      {/* Flexible Master-Detail Workbench */}
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <LeftNavAndQueue
          activeTab={activeTab}
          onTabChange={handleTabChange}
          queueOpen={isQueueOpen}
          onToggleQueue={() => setIsQueueOpen((prev) => !prev)}
          incidents={incidents}
          activeIncidentId={state.incident_id}
          onSelectIncident={(id) => void handleSelectIncident(id)}
        />

        {/* Center Decision & Live Map Workbench */}
        <main className="cz-scroll flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-y-auto bg-[#090F1D] p-3.5 lg:overflow-hidden">
          {activeTab === "workbench" && (
            <>
              {/* Golden-Hour Decision Hero Strip */}
              <div className="flex shrink-0 flex-wrap items-center justify-between gap-2.5 rounded-xl border border-slate-700/60 bg-[#10192D]/95 px-3.5 py-2.5 shadow-lg shadow-black/25">
                {state.incident_active && selectedHospital ? (
                  <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
                    {bypassedHospital && (
                      <div className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/45 bg-rose-500/12 px-2.5 py-1 text-xs font-semibold text-rose-200">
                        <span>⚠️</span>
                        <span>
                          Bypassed <strong className="text-rose-100">{bypassedHospital.name}</strong> (
                          {Math.round(bypassedHospital.eta_minutes)} min) — Lacks 24/7 CT / Trauma ICU
                        </span>
                      </div>
                    )}
                    <div className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-400/50 bg-emerald-500/15 px-3 py-1 text-xs font-semibold text-emerald-100 shadow-sm shadow-emerald-950/40">
                      <span>✅</span>
                      <span>
                        Direct to <strong className="text-white">{selectedHospital.name}</strong> (
                        <span className="tabular">{Math.round(selectedHospital.eta_minutes)} min</span> ·{" "}
                        {tplShort(selectedHospital.tpl_level)} ·{" "}
                        <span className="tabular">{selectedHospital.icu_beds_available} ICU</span>) — Secondary Transfer
                        Avoided
                      </span>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center gap-2 text-xs text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-sky-400" />
                    <span>
                      Select a preset from <strong className="text-white">Demo Scenarios ▾</strong> or search any Indian
                      location on the map to launch Golden-Hour orchestration.
                    </span>
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => setMirrorOpen(true)}
                  className="shrink-0 rounded-lg border border-emerald-400/45 bg-gradient-to-r from-emerald-500/20 to-sky-500/20 px-3 py-1 text-xs font-bold text-emerald-100 transition hover:from-emerald-500/30 hover:to-sky-500/30"
                >
                  📱 Bystander &amp; ER View
                </button>
              </div>

              {/* 7 / 5 Side-by-Side Workspace */}
              <div className="grid min-h-0 flex-1 grid-cols-1 gap-3.5 xl:grid-cols-12">
                {/* Left 7 Cols: Interactive Corridor Map + Live Acoustic Gate & Vitals Bar */}
                <div className="flex min-h-0 flex-col gap-3 xl:col-span-7">
                  <CorridorMap
                    state={state}
                    onMapClick={(lat, lon) => void handleMapClick(lat, lon)}
                    onSearchLocation={(q) => void handleSearchLocation(q)}
                    busy={busyKey === "MAP_CLICK"}
                    layoutKey={layoutKey}
                  />

                  {/* Dual-Mode Speech-Band Clarity & Vitals Bar */}
                  <div className="flex shrink-0 flex-wrap items-center justify-between gap-2.5 rounded-xl border border-slate-700/60 bg-[#10192D]/95 px-3.5 py-2.5 shadow-md shadow-black/20">
                    <div className="flex items-center gap-2.5">
                      <span className="text-xs font-bold tracking-wide text-slate-300">
                        {monitor.active ? "Live Clarity" : "Speech Clarity"}
                      </span>
                      <div className="relative h-2.5 w-28 overflow-hidden rounded-full bg-[#090F1D] ring-1 ring-slate-700/80 sm:w-36">
                        <div
                          className={`h-full transition-all duration-75 ${lowClarity ? "bg-rose-500" : "bg-emerald-400"}`}
                          style={{ width: `${clarityPct}%` }}
                        />
                        <div
                          className="absolute bottom-0 top-0 w-0.5 bg-rose-400"
                          style={{ left: `${Math.round(SPEECH_CLARITY_THRESHOLD * 100)}%` }}
                        />
                      </div>
                      <span className={`tabular font-mono text-xs font-extrabold ${lowClarity ? "text-rose-400" : "text-emerald-300"}`}>
                        {clarityPct}%
                      </span>
                      <Pill tone={lowClarity ? "rose" : "emerald"}>
                        {lowClarity ? "Use 1-Tap Icons" : "Voice Clear"}
                      </Pill>
                    </div>

                    <div className="flex items-center gap-2">
                      {state.paramedic_vitals && (
                        <span className="tabular hidden text-xs font-medium text-slate-300 sm:inline">
                          GCS <strong className="font-mono text-white">{state.paramedic_vitals.consciousness_gcs}/15</strong>{" "}
                          · <strong className="font-mono text-sky-300">{state.paramedic_vitals.blood_pressure}</strong>
                        </span>
                      )}
                      {state.paramedic_vitals && (
                        <Pill tone={TIER_TONE[state.paramedic_vitals.iss_risk_tier]}>
                          {state.paramedic_vitals.iss_risk_tier}
                        </Pill>
                      )}
                      <button
                        type="button"
                        onClick={() => setCenterTab("voice")}
                        className="rounded-lg border border-sky-400/45 bg-sky-500/15 px-2.5 py-1 text-xs font-bold text-sky-200 transition hover:bg-sky-500/25"
                      >
                        🎙 Voice (ta/en)
                      </button>
                    </div>
                  </div>
                </div>

                {/* Right 5 Cols: Decision Tabs */}
                <section className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-slate-700/60 bg-[#10192D]/95 shadow-lg shadow-black/25 xl:col-span-5">
                  <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-800/90 bg-[#0B1325] px-3 py-2">
                    <div className="flex flex-wrap items-center gap-1 rounded-lg border border-slate-800 bg-[#090F1D] p-0.5">
                      {(
                        [
                          ["routing", `1. Hospital Routing (${state.hospital_candidates.length})`],
                          ["voice", "2. Dual-Mode Triage"],
                          ["edar", "3. eDAR Packet"],
                        ] as const
                      ).map(([tabKey, label]) => (
                        <button
                          key={tabKey}
                          type="button"
                          onClick={() => setCenterTab(tabKey)}
                          className={`rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                            centerTab === tabKey
                              ? "bg-[#10192D] text-sky-200 shadow-sm ring-1 ring-sky-400/45"
                              : "text-slate-400 hover:text-slate-200"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="cz-scroll min-h-0 flex-1 overflow-y-auto p-3.5">
                    {centerTab === "routing" && (
                      <HospitalScoringTable
                        state={state}
                        heartbeats={heartbeats}
                        lastHeartbeatIst={lastHeartbeatIst}
                      />
                    )}
                    {centerTab === "voice" && (
                      <VoiceAudioConsole
                        state={state}
                        monitor={monitor}
                        manualClarity={manualClarity}
                        onManualClarityChange={setManualClarity}
                        updating={busyKey === "VITALS"}
                        onUpdateVitals={(note, ratio) => void handleUpdateVitals(note, ratio)}
                        onDispatchCallerCall={(text, lang, ratio) => void handleDispatchCallerCall(text, lang, ratio)}
                        onDispatchVisualIcons={(icons, ratio) => void handleDispatchVisualIcons(icons, ratio)}
                      />
                    )}
                    {centerTab === "edar" && (
                      <CenterEdarPacketView
                        state={state}
                        updatingStage={busyKey === "STAGE"}
                        onApprove={() => {
                          if (state.incident_id) void handleStageChange(state.incident_id, "EDAR_SUBMITTED");
                        }}
                      />
                    )}
                  </div>
                </section>
              </div>
            </>
          )}

          {activeTab === "map" && (
            <CorridorMap
              state={state}
              onMapClick={(lat, lon) => void handleMapClick(lat, lon)}
              onSearchLocation={(q) => void handleSearchLocation(q)}
              busy={busyKey === "MAP_CLICK"}
              expanded
              layoutKey={layoutKey}
            />
          )}

          {activeTab === "edar" && (
            <div className="cz-scroll flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
              {!inspectorOpen && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => setInspectorOpen(true)}
                    className="rounded-md border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 font-mono text-xs font-bold text-cyan-200 hover:bg-cyan-500/20"
                  >
                    Show ER Inspector ]
                  </button>
                </div>
              )}
              <EdarLedgerView
                incidents={incidents}
                onOpenIncident={(id) => void handleSelectIncident(id)}
                onApproveEdar={(id, stage) => void handleStageChange(id, stage)}
              />
            </div>
          )}

          {activeTab === "benchmarks" && (
            <div className="cz-scroll flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
              {!inspectorOpen && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => setInspectorOpen(true)}
                    className="rounded-md border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 font-mono text-xs font-bold text-cyan-200 hover:bg-cyan-500/20"
                  >
                    Show ER Inspector ]
                  </button>
                </div>
              )}
              <BenchmarkMetricsView />
            </div>
          )}
        </main>

        {/* Collapsible Right Inspector Panel (320px) */}
        <RightInspector
          state={state}
          open={inspectorOpen}
          liveEtaSeconds={liveEtaSeconds}
          onClose={() => setInspectorOpen(false)}
          onStageChange={(stage) => {
            if (state.incident_id) void handleStageChange(state.incident_id, stage);
          }}
        />
      </div>

      <BystanderERMirrorModal
        open={mirrorOpen}
        onClose={() => setMirrorOpen(false)}
        state={state}
        liveEtaSeconds={liveEtaSeconds}
      />

      <CustomSimulator
        open={simulatorOpen}
        onClose={() => setSimulatorOpen(false)}
        onSubmit={(payload) => void handleCustomSubmit(payload)}
        current={state.crash_input}
        submitting={busyKey === "CUSTOM"}
      />
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <OperationsWorkbench />
    </ToastProvider>
  );
}
