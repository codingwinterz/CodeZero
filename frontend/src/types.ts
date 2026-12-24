// Mirrors backend/app/models/schemas.py (Pydantic v2) — keep in sync.

export type CorridorId = "NH-48_CHENNAI" | "NH-16_ODISHA";
export type TPLLevel = "TPL-1 (Apex Trauma)" | "TPL-2 (District Trauma)" | "PHC / Basic Clinic" | "Unverified";
export type BleedingSeverity = "NONE" | "MODERATE" | "SEVERE" | "CRITICAL_SUSPECTED";
export type ISSRiskTier = "LOW" | "MODERATE" | "HIGH" | "CRITICAL";
export type HospitalStatus =
  | "SELECTED"
  | "STABILISE_FIRST"
  | "TRANSFER_TARGET"
  | "STANDBY"
  | "REJECTED"
  | "UNVERIFIED";
export type Recommendation =
  | "DIRECT_TO_TRAUMA_CENTRE"
  | "STABILISE_THEN_TRANSFER"
  | "STABILISE_FIRST"
  | "NO_CAPABLE_FACILITY";
export type ChecklistPriority = "STAT" | "HIGH" | "STANDARD";
export type StatusStage = "TRIAGED" | "AMBULANCE_EN_ROUTE" | "ER_WARM_READY" | "EDAR_SUBMITTED";
export type GeoSource =
  | "GOOGLE_PLACES_ROUTES"
  | "LIVE_OSM_OVERPASS"
  | "LIVE_OSRM_NOMINATIM"
  | "STATIC_CORRIDOR_FALLBACK";

export interface GeoSearchResult {
  query: string;
  display_name: string;
  latitude: number;
  longitude: number;
  corridor_id: CorridorId;
  source: GeoSource;
}

export interface CrashTriggerRequest {
  corridor_id: CorridorId;
  latitude: number;
  longitude: number;
  peak_g_force: number;
  vehicle_type: string;
  rollover_detected: boolean;
  caller_language: string;
  caller_transcript: string;
  paramedic_transcript: string | null;
  speech_clarity_ratio: number;
  visual_triage_icons?: string[];
  good_samaritan_name: string;
  good_samaritan_phone: string | null;
  highway_km_marker: string | null;
  weather_condition: string;
  scenario_id: string | null;
}

export interface GoodSamaritanPass {
  certificate_id: string;
  issued_at_ist: string;
  statute_reference: string;
  responder_name: string;
  corridor_id: string;
  latitude: number;
  longitude: number;
  gps_coordinates: string;
  verification_hash_sha256: string;
  statutory_rights_summary: string[];
  issuing_authority: string;
}

export interface ParamedicVitals {
  consciousness_gcs: number;
  estimated_age_sex: string;
  blood_pressure: string;
  suspected_injuries: string[];
  bleeding_severity: BleedingSeverity;
  iss_risk_tier: ISSRiskTier;
  estimated_iss_score: number;
  speech_clarity_ratio: number;
  visual_triage_icons?: string[];
  extraction_confidence: number;
  fallback_triggered: boolean;
  fallback_reason: string | null;
  airway_cardiac_emergency: boolean;
  airway_evidence: string[];
  entrapment_reported: boolean;
  triage_source: string;
  caller_language: string;
  translated_summary: string;
}

export interface DecisionReason {
  code: string;
  effect: "SELECT" | "REJECT" | "PENALTY" | "INFO";
  message: string;
  points: number | null;
}

export interface HospitalCandidate {
  hospital_id: string;
  name: string;
  corridor_id: string;
  distance_km: number;
  eta_minutes: number;
  tpl_level: TPLLevel;
  /** null means unknown, not "no". */
  has_ct_scan: boolean | null;
  has_blood_bank: boolean | null;
  has_neurosurgery: boolean | null;
  icu_beds_available: number | null;
  capability_source: "PRESET_DATA" | "UNVERIFIED";
  eta_source: "PRESET_DATA" | "OSRM" | "GOOGLE" | "ESTIMATE";
  contact_hotline: string | null;
  latitude: number | null;
  longitude: number | null;
  routing_score: number;
  selected: boolean;
  status: HospitalStatus;
  rejection_reason: string | null;
  selection_rationale: string | null;
  score_components: Record<string, number>;
  reasons: DecisionReason[];
  what_would_change: string | null;
}

export interface ERPrepChecklistItem {
  item_id: string;
  category: string;
  action: string;
  priority: ChecklistPriority;
  assigned_unit: string;
  lead_time_minutes: number;
  status: "DISPATCHED" | "READY" | "PENDING";
}

export interface EDARPoliceReport {
  edar_case_id: string;
  incident_timestamp_ist: string;
  state_code: string;
  police_station_jurisdiction: string;
  corridor_highway_code: string;
  highway_km_marker: string;
  gps_latitude: number;
  gps_longitude: number;
  highway_geometry_context: string;
  road_surface_and_weather: string;
  vehicle_involvement_type: string;
  collision_mechanism: string;
  impact_telemetry_peak_g: number;
  injury_severity_classification: string;
  receiving_trauma_centre: string;
  good_samaritan_certificate_ref: string;
  sanjaya_blackspot_flag: boolean;
  extrication_and_rescue_flag: boolean;
  sanjaya_blackspot_id: string;
  manual_time_saved_mins: number;
  populated_field_count: number;
  irad_sync_status: string;
}

export interface CodeZeroState {
  incident_active: boolean;
  incident_id: string | null;
  scenario_key: string | null;
  triggered_at_ist: string | null;
  corridor_id: string | null;
  crash_input: CrashTriggerRequest | null;
  good_samaritan_pass: GoodSamaritanPass | null;
  paramedic_vitals: ParamedicVitals | null;
  selected_hospital: HospitalCandidate | null;
  hospital_candidates: HospitalCandidate[];
  recommendation: Recommendation | null;
  transfer_target: HospitalCandidate | null;
  decision_reasons: DecisionReason[];
  max_bypass_minutes: number | null;
  extrication_unit_dispatched: boolean;
  extrication_reason: string | null;
  er_prep_checklist: ERPrepChecklistItem[];
  edar_police_report: EDARPoliceReport | null;
  golden_hour_target_mins: number;
  projected_door_to_ct_mins: number | null;
  pipeline_latency_ms?: number | null;
  status_stage?: StatusStage;
  created_at_epoch?: number | null;
  resolved_road_name?: string | null;
  geo_source?: GeoSource;
  route_polyline?: [number, number][];
  heartbeat_timestamp_ist?: string | null;
  scene_eta_minutes: number | null;
  scene_eta_source: "PRESET_BASE" | "ASSUMED" | null;
  scene_eta_base_name: string | null;
  hospital_arrival_minutes: number | null;
  live_scene_eta_seconds: number | null;
  live_eta_seconds: number | null;
  bay_locked_at_ist: string | null;
  system_alerts: string[];
}

export interface IncidentSummary {
  incident_id: string;
  scenario_key: string | null;
  corridor_id: string;
  road_name: string;
  iss_risk_tier: ISSRiskTier;
  selected_hospital_name: string;
  eta_minutes: number | null;
  peak_g_force: number;
  speech_clarity_ratio: number;
  fallback_triggered: boolean;
  extrication_unit_dispatched: boolean;
  status_stage: StatusStage;
  created_at_epoch: number;
  triggered_at_ist: string;
  edar_case_id: string | null;
  geo_source: string;
}

export interface HeartbeatFrame {
  type: "heartbeat";
  timestamp_ist: string;
  active_incident_id: string | null;
  live_scene_eta_seconds: number | null;
  live_eta_seconds: number | null;
  incidents: IncidentSummary[];
}

export interface BenchmarkPayload {
  meta: {
    seed?: number;
    generated_at_ist?: string;
    python?: string;
    notes?: string[];
  };
  summary: {
    total_incidents_evaluated: number;
    latency_end_to_end: { mean_ms: number; p50_ms: number; p95_ms: number; max_ms: number };
    secondary_transfer_avoidance: { critical_incidents: number; avoided: number; rate_pct: number };
    triage_fidelity: { under_triage_rate_pct: number; under_triaged_count: number; non_critical_routed_to_tpl1: number; non_critical_total: number };
    extrication: { accuracy_pct: number; sensitivity_pct: number; specificity_pct: number; true_positive: number; false_positive: number };
    speech_clarity_fallback: { threshold_ratio: number; cohort_d_fallback_rate_pct: number; cohorts_abc_false_fallback_rate_pct: number };
    edar: { fields_populated: number; fields_possible: number; cumulative_constable_minutes_saved: number; cumulative_constable_hours_saved: number };
    per_cohort: Record<string, { description: string; n: number; tier_distribution: Record<string, number>; fallback_triggered: number; extrication_dispatched: number; latency: { p95_ms: number } }>;
  };
}

export const EMPTY_STATE: CodeZeroState = {
  incident_active: false,
  incident_id: null,
  scenario_key: null,
  triggered_at_ist: null,
  corridor_id: null,
  crash_input: null,
  good_samaritan_pass: null,
  paramedic_vitals: null,
  selected_hospital: null,
  hospital_candidates: [],
  recommendation: null,
  transfer_target: null,
  decision_reasons: [],
  max_bypass_minutes: null,
  extrication_unit_dispatched: false,
  extrication_reason: null,
  er_prep_checklist: [],
  edar_police_report: null,
  golden_hour_target_mins: 60,
  projected_door_to_ct_mins: null,
  pipeline_latency_ms: null,
  status_stage: "TRIAGED",
  created_at_epoch: null,
  resolved_road_name: null,
  geo_source: "STATIC_CORRIDOR_FALLBACK",
  route_polyline: [],
  heartbeat_timestamp_ist: null,
  scene_eta_minutes: null,
  scene_eta_source: null,
  scene_eta_base_name: null,
  hospital_arrival_minutes: null,
  live_scene_eta_seconds: null,
  live_eta_seconds: null,
  bay_locked_at_ist: null,
  system_alerts: [],
};

export function isCodeZeroState(value: unknown): value is CodeZeroState {
  return (
    typeof value === "object" &&
    value !== null &&
    "incident_active" in value &&
    "hospital_candidates" in value
  );
}

export function isHeartbeatFrame(value: unknown): value is HeartbeatFrame {
  return (
    typeof value === "object" &&
    value !== null &&
    (value as { type?: string }).type === "heartbeat"
  );
}
