import { useCallback, useEffect, useState } from "react";
import { api, ApiError, CORRIDOR_DEFAULTS, inferCorridorFromLatLon, type ScenarioKey } from "./api";
import { BystanderERMirrorModal } from "./components/BystanderERMirrorModal";
import { CommandHeader } from "./components/CommandHeader";
import { CorridorMap } from "./components/CorridorMap";
import { CustomSimulator } from "./components/CustomSimulator";
import { DecisionBanner } from "./components/DecisionBanner";
import { ExplainDecisionPanel } from "./components/ExplainDecisionPanel";
import { LeftNavAndQueue, type NavTab } from "./components/LeftNavAndQueue";
import { RightInspector } from "./components/RightInspector";
import { BenchmarkMetricsView, EdarLedgerView } from "./components/SecondaryViews";
import { ToastProvider, useToast } from "./components/Toast";
import { Pill } from "./components/ui";
import { VoiceAudioConsole, type CallerLangOption } from "./components/VoiceAudioConsole";
import { SPEECH_CLARITY_THRESHOLD, useSpeechClarityMonitor } from "./hooks/useSpeechClarityMonitor";
import { useCodeZeroSocket } from "./hooks/useCodeZeroSocket";
import { applyHeartbeat } from "./hooks/useLiveState";
import { formatGps, formatIST, TIER_TONE } from "./lib/format";
import {
  EMPTY_STATE,
  type CodeZeroState,
  type CrashTriggerRequest,
  type HeartbeatFrame,
  type IncidentSummary,
  type StatusStage,
} from "./types";

type CenterTab = "routing" | "voice" | "edar";

const EDAR_SAVED = "Saved locally; CCTNS/iRAD submission is planned";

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
  const fields: [label: string, value: string, sources: (keyof typeof edar)[]][] = [
    ["eDAR Case ID", edar.edar_case_id, []],
    ["Timestamp (IST)", formatIST(edar.incident_timestamp_ist), []],
    ["State & Jurisdiction", `${edar.state_code} · ${edar.police_station_jurisdiction}`, ["state_code"]],
    ["Highway", edar.corridor_highway_code, ["corridor_highway_code"]],
    ["KM Marker", edar.highway_km_marker, ["highway_km_marker"]],
    ["GPS Pin", formatGps(edar.gps_latitude, edar.gps_longitude), ["gps_latitude"]],
    ["Road Geometry", edar.highway_geometry_context, ["highway_geometry_context"]],
    ["Surface & Weather", edar.road_surface_and_weather, ["road_surface_and_weather"]],
    ["Vehicle & Impact", `${edar.vehicle_involvement_type} · ${edar.impact_telemetry_peak_g.toFixed(1)}G`, ["impact_telemetry_peak_g"]],
    ["Collision Mechanism", edar.collision_mechanism, []],
    ["Injury Severity", edar.injury_severity_classification, []],
    ["Receiving Trauma Centre", edar.receiving_trauma_centre, ["receiving_trauma_centre"]],
    ["Good Samaritan Ref", edar.good_samaritan_certificate_ref, []],
    ["Sanjaya Blackspot", edar.sanjaya_blackspot_id, ["sanjaya_blackspot_id"]],
    ["Extrication", edar.extrication_and_rescue_flag ? "Requested" : "Not requested", []],
    ["Status", filed ? EDAR_SAVED : "Draft, not sent", []],
  ];

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
            iRAD / eDAR &amp; Sanjaya Packet
          </h3>
          <Pill tone="emerald" title="Our assumption, not a measurement">
            {edar.populated_field_count}/18 fields filled · est. ~{edar.assumed_manual_entry_min} min manual entry (assumption)
          </Pill>
          {edar.sanjaya_blackspot_flag && (
            <Pill tone="rose" dot>
              BLACKSPOT (PRESET)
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
          {filed ? EDAR_SAVED : "Approve eDAR draft"}
        </button>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {fields.map(([label, val, sources]) => (
          <div key={label} className="rounded-lg border border-[#1F2937] bg-[#0B101B] px-3 py-2">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              {label}
              {sources.some((f) => edar.preset_fields.includes(f)) && (
                <span className="ml-1.5 rounded border border-amber-500/40 px-1 text-amber-300">preset</span>
              )}
            </div>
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
    if (typeof next.pipeline_latency_ms === "number") {
      setLatency({ value: next.pipeline_latency_ms, source: "server" });
    } else if (typeof roundTripMs === "number") {
      setLatency({ value: roundTripMs, source: "rtt" });
    }
  }, []);

  const handleHeartbeat = useCallback((frame: HeartbeatFrame) => {
    if (Array.isArray(frame.incidents)) {
      setIncidents(frame.incidents);
    }
    setState((prev) => applyHeartbeat(prev, frame));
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
      highway_km_marker: null,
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
        highway_km_marker: loc.display_name,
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
          highway_km_marker: defaults.km,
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
          highway_km_marker: defaults.km,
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
      const { data } = await api.getIncident(incidentId);
      applyState(data);
      toast(`Showing ${incidentId} on this screen only.`, "info");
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
          ? `eDAR draft approved. ${EDAR_SAVED}.`
          : `Incident stage updated to ${stage}.`,
        "success",
      );
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to update incident stage.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleSetBayLock = async (locked: boolean) => {
    if (!state.incident_id) return;
    setBusyKey("BAY");
    try {
      applyState((await api.setBayLock(state.incident_id, locked)).data);
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to update the trauma bay.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const handleReset = async () => {
    setBusyKey("RESET");
    try {
      applyState((await api.resetDemo()).data);
      setIncidents([]);
      setLatency(null);
      setActiveTab("workbench");
      setCenterTab("routing");
      toast("Demo reset on all screens.", "success");
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Failed to reset the demo.", "error");
    } finally {
      setBusyKey(null);
    }
  };

  const effectiveClarity = monitor.active && monitor.liveClarity !== null ? monitor.liveClarity : manualClarity;
  const clarityPct = Math.round(Math.min(100, Math.max(0, effectiveClarity * 100)));
  const lowClarity = effectiveClarity < SPEECH_CLARITY_THRESHOLD || !!state.paramedic_vitals?.fallback_triggered;
  const layoutKey = `${activeTab}-${isQueueOpen}-${inspectorOpen}`;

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
        onReset={() => void handleReset()}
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
                {state.incident_active ? (
                  <div className="min-w-0 flex-1">
                    <DecisionBanner state={state} />
                    {state.geo_notice && (
                      <p role="status" className="mt-1.5 text-xs font-semibold text-amber-200">
                        {state.geo_notice}
                      </p>
                    )}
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

                {state.bay_locked_at_ist && (
                  <Pill tone="emerald" dot>
                    Bay locked {formatIST(state.bay_locked_at_ist).replace(/.*,\s*/, "")}
                  </Pill>
                )}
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
                          ["routing", "1. Explain Decision"],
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
                      <ExplainDecisionPanel state={state} />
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
        busy={busyKey === "BAY"}
        onSetBayLock={(locked) => void handleSetBayLock(locked)}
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
