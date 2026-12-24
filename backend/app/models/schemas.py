from __future__ import annotations

from typing import Annotated, Literal, Optional
from pydantic import BaseModel, Field


TPLLevel = Literal[
    "TPL-1 (Apex Trauma)",
    "TPL-2 (District Trauma)",
    "PHC / Basic Clinic",
    "Unverified",
]

BleedingSeverity = Literal[
    "NONE",
    "MODERATE",
    "SEVERE",
    "CRITICAL_SUSPECTED",
]

ISSRiskTier = Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]

HospitalStatus = Literal["SELECTED", "STABILISE_FIRST", "TRANSFER_TARGET", "STANDBY", "REJECTED", "UNVERIFIED"]

Recommendation = Literal[
    "DIRECT_TO_TRAUMA_CENTRE",
    "STABILISE_THEN_TRANSFER",
    "STABILISE_FIRST",
    "NO_CAPABLE_FACILITY",
]

ReasonEffect = Literal["SELECT", "REJECT", "PENALTY", "INFO"]

ChecklistPriority = Literal["STAT", "HIGH", "STANDARD"]

StatusStage = Literal[
    "TRIAGED",
    "AMBULANCE_EN_ROUTE",
    "ER_WARM_READY",
    "EDAR_SUBMITTED",
]


class CrashTriggerRequest(BaseModel):
    """Incoming crash telemetry and audio triage payload."""

    corridor_id: Literal["NH-48_CHENNAI", "NH-16_ODISHA"] = Field(
        default="NH-48_CHENNAI",
        description="Active Indian National Highway trauma corridor identifier.",
    )
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Crash GPS latitude.")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Crash GPS longitude.")
    peak_g_force: float = Field(..., gt=0.0, le=50.0, description="Peak deceleration in G.")
    vehicle_type: str = Field(
        ...,
        min_length=2,
        max_length=60,
        description="Vehicle classification (e.g. Two-Wheeler, Heavy-Truck-Collision).",
    )
    rollover_detected: bool = Field(
        default=False,
        description="Whether IMU sensors detected vehicle rollover or ejection.",
    )
    caller_language: str = Field(
        default="Tamil",
        max_length=30,
        description="Primary language of the emergency caller.",
    )
    caller_transcript: str = Field(
        default="",
        max_length=2000,
        description="ASR transcript from the Good Samaritan / bystander call.",
    )
    paramedic_transcript: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Voice triage note from arriving 108 ambulance paramedic.",
    )
    speech_clarity_ratio: float = Field(
        default=0.78,
        ge=0.0,
        le=1.0,
        description="Speech-band (300-3400 Hz) to broadband audio clarity ratio (0.0-1.0).",
    )
    visual_triage_icons: list[Annotated[str, Field(max_length=40)]] = Field(
        default_factory=list,
        max_length=8,
        description="1-Tap Visual Emergency Icons selected for loud highway triage.",
    )
    good_samaritan_name: str = Field(
        default="Anonymous Citizen Responder",
        max_length=80,
        description="Optional responder label (anonymity preserved under Section 134A).",
    )
    good_samaritan_phone: Optional[str] = Field(
        default=None,
        max_length=30,
        description="Optional masked callback reference.",
    )
    highway_km_marker: Optional[str] = Field(
        default=None,
        max_length=200,
        description="Nearest NHAI kilometer stone / landmark.",
    )
    weather_condition: str = Field(
        default="Clear",
        max_length=120,
        description="Environmental condition at crash site.",
    )
    scenario_id: Optional[str] = Field(
        default=None,
        max_length=60,
        description="Optional deterministic scenario identifier.",
    )


class GoodSamaritanPass(BaseModel):
    """Statutory legal protection pass under Motor Vehicles (Amendment) Act, 2019 - Section 134A."""

    certificate_id: str = Field(..., description="Unique digital protection certificate ID.")
    issued_at_ist: str = Field(..., description="Timestamp in Indian Standard Time (+05:30).")
    statute_reference: str = Field(
        ...,
        description="Applicable Indian statutory protection reference.",
    )
    responder_name: str = Field(..., description="Citizen responder label.")
    corridor_id: str = Field(..., description="Highway corridor where aid was rendered.")
    latitude: float = Field(..., description="Verified crash GPS latitude.")
    longitude: float = Field(..., description="Verified crash GPS longitude.")
    gps_coordinates: str = Field(..., description="Formatted GPS pin string.")
    verification_hash_sha256: str = Field(
        ...,
        min_length=64,
        max_length=64,
        description="SHA-256 tamper-evident verification digest.",
    )
    statutory_rights_summary: list[str] = Field(
        ...,
        min_length=1,
        description="Bullet summary of legal rights under Section 134A.",
    )
    issuing_authority: str = Field(..., description="Digital issuing protocol identifier.")


class ParamedicVitals(BaseModel):
    """Structured clinical triage vitals extracted from audio or kinematic fallback."""

    consciousness_gcs: int = Field(
        ...,
        ge=3,
        le=15,
        description="Glasgow Coma Scale score (3-15).",
    )
    estimated_age_sex: str = Field(..., description="Estimated patient demographic profile.")
    blood_pressure: str = Field(..., description="Systolic/diastolic blood pressure reading or estimate.")
    suspected_injuries: list[str] = Field(
        default_factory=list,
        description="List of suspected trauma injuries.",
    )
    bleeding_severity: BleedingSeverity = Field(..., description="Hemorrhage severity tier.")
    iss_risk_tier: ISSRiskTier = Field(
        ...,
        description="Estimated Injury Severity Score (ISS) trauma risk tier.",
    )
    estimated_iss_score: int = Field(
        ...,
        ge=1,
        le=75,
        description="Approximate Injury Severity Score (1-75).",
    )
    speech_clarity_ratio: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        description="Speech-band (300-3400 Hz) clarity ratio (0.0-1.0).",
    )
    visual_triage_icons: list[str] = Field(
        default_factory=list,
        description="1-Tap Visual Emergency Icons tapped by responder.",
    )
    extraction_confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence score of clinical extraction (0.54 when speech clarity < 35%).",
    )
    fallback_triggered: bool = Field(
        ...,
        description="True if low speech-band clarity suggested 1-Tap Visual Icons & kinematic fallback.",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Explanation when kinematic fallback mode is activated.",
    )
    airway_cardiac_emergency: bool = Field(
        default=False,
        description="True if the transcript or icons indicate no breathing, no pulse or choking.",
    )
    airway_evidence: list[str] = Field(
        default_factory=list,
        description="Phrases or icons that set airway_cardiac_emergency.",
    )
    entrapment_reported: bool = Field(
        default=False,
        description="True if a transcript says someone is trapped or pinned.",
    )
    triage_source: str = Field(
        ...,
        description="Pipeline provenance for extracted vitals.",
    )
    caller_language: str = Field(..., description="Language detected on caller channel.")
    translated_summary: str = Field(
        ...,
        description="Concise English clinical summary for trauma dispatch.",
    )


class DecisionReason(BaseModel):
    """One machine-readable rule that fired while making a routing decision."""

    code: str
    effect: ReasonEffect
    message: str
    points: Optional[float] = Field(default=None, description="Score change caused by this rule, if any.")


class HospitalCandidate(BaseModel):
    """Hospital facility metadata and CoERS TPL routing evaluation."""

    hospital_id: str
    name: str
    corridor_id: str
    distance_km: float = Field(..., ge=0.0)
    eta_minutes: float = Field(..., gt=0.0)
    tpl_level: TPLLevel
    has_ct_scan: Optional[bool] = Field(..., description="None means unknown.")
    has_blood_bank: Optional[bool] = Field(..., description="None means unknown.")
    has_neurosurgery: Optional[bool] = Field(..., description="None means unknown.")
    icu_beds_available: Optional[int] = Field(..., ge=0, description="None means unknown.")
    capability_source: Literal["PRESET_DATA", "UNVERIFIED"] = Field(
        default="PRESET_DATA",
        description="PRESET_DATA is the bundled demo dataset, not a live hospital feed.",
    )
    eta_source: Literal["PRESET_DATA", "OSRM", "GOOGLE", "ESTIMATE"] = "PRESET_DATA"
    contact_hotline: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    routing_score: float = Field(default=0.0, description="Composite CoERS TPL + ETA score.")
    selected: bool = Field(default=False)
    status: HospitalStatus = Field(default="STANDBY")
    rejection_reason: Optional[str] = Field(
        default=None,
        description="Explicit clinical reason if facility is bypassed/rejected.",
    )
    selection_rationale: Optional[str] = Field(
        default=None,
        description="Clinical justification for selecting or holding the facility on standby.",
    )
    score_components: dict[str, float] = Field(
        default_factory=dict,
        description="Points per scoring component; they sum to the unclipped routing score.",
    )
    reasons: list[DecisionReason] = Field(default_factory=list)
    what_would_change: Optional[str] = Field(
        default=None,
        description="The smallest change that would alter this hospital's outcome.",
    )


class ERPrepChecklistItem(BaseModel):
    """Pre-arrival trauma bay activation checklist item for receiving hospital."""

    item_id: str
    category: str
    action: str
    priority: ChecklistPriority
    assigned_unit: str
    lead_time_minutes: int = Field(..., ge=1)
    status: Literal["DISPATCHED", "READY", "PENDING"] = "DISPATCHED"


class EDARPoliceReport(BaseModel):
    """18-field auto-populated iRAD / eDAR digital police crash packet."""

    # 18 Core iRAD / eDAR Fields
    edar_case_id: str = Field(..., description="Field 01: Unique eDAR incident identifier.")
    incident_timestamp_ist: str = Field(..., description="Field 02: Crash timestamp in IST.")
    state_code: str = Field(..., description="Field 03: State code (TN / OD).")
    police_station_jurisdiction: str = Field(..., description="Field 04: Jurisdictional police station.")
    corridor_highway_code: str = Field(..., description="Field 05: National Highway designation.")
    highway_km_marker: str = Field(..., description="Field 06: NHAI kilometer chainage marker.")
    gps_latitude: float = Field(..., description="Field 07: Crash pin latitude.")
    gps_longitude: float = Field(..., description="Field 08: Crash pin longitude.")
    highway_geometry_context: str = Field(..., description="Field 09: Road geometry & carriageway profile.")
    road_surface_and_weather: str = Field(..., description="Field 10: Surface & ambient weather condition.")
    vehicle_involvement_type: str = Field(..., description="Field 11: Vehicle class involved.")
    collision_mechanism: str = Field(..., description="Field 12: Kinematic collision classification.")
    impact_telemetry_peak_g: float = Field(..., description="Field 13: Recorded peak deceleration (G).")
    injury_severity_classification: str = Field(..., description="Field 14: Clinical trauma severity grade.")
    receiving_trauma_centre: str = Field(..., description="Field 15: Assigned receiving hospital.")
    good_samaritan_certificate_ref: str = Field(..., description="Field 16: Linked Section 134A pass ID.")
    sanjaya_blackspot_flag: bool = Field(default=True, description="Field 17: CoERS Sanjaya blackspot hit.")
    extrication_and_rescue_flag: bool = Field(..., description="Field 18: Heavy hydraulic extrication flag.")

    # Operational telemetry metadata
    sanjaya_blackspot_id: str = Field(..., description="Matched Sanjaya blackspot registry code.")
    manual_time_saved_mins: int = Field(
        default=42,
        description="Estimated police field documentation time saved in minutes.",
    )
    populated_field_count: int = Field(default=18, description="Number of iRAD/eDAR fields populated.")
    irad_sync_status: str = Field(
        default="DRAFT_NOT_SENT",
        description="Synchronization status with MoRTH iRAD/eDAR portal.",
    )


class CodeZeroState(BaseModel):
    """Complete live orchestration state broadcast over REST and WebSocket."""

    incident_active: bool = False
    incident_id: Optional[str] = None
    scenario_key: Optional[str] = None
    triggered_at_ist: Optional[str] = None
    corridor_id: Optional[str] = None
    crash_input: Optional[CrashTriggerRequest] = None
    good_samaritan_pass: Optional[GoodSamaritanPass] = None
    paramedic_vitals: Optional[ParamedicVitals] = None
    selected_hospital: Optional[HospitalCandidate] = None
    hospital_candidates: list[HospitalCandidate] = Field(default_factory=list)
    recommendation: Optional[Recommendation] = None
    transfer_target: Optional[HospitalCandidate] = Field(
        default=None,
        description="Trauma-capable hospital to transfer to after stabilisation at selected_hospital.",
    )
    decision_reasons: list[DecisionReason] = Field(default_factory=list)
    max_bypass_minutes: Optional[float] = None
    extrication_unit_dispatched: bool = False
    extrication_reason: Optional[str] = None
    er_prep_checklist: list[ERPrepChecklistItem] = Field(default_factory=list)
    edar_police_report: Optional[EDARPoliceReport] = None
    golden_hour_target_mins: int = 60
    projected_door_to_ct_mins: Optional[float] = None
    pipeline_latency_ms: Optional[float] = Field(
        default=None,
        description="Server-side in-process engine pipeline execution time (ms) for this incident.",
    )
    status_stage: StatusStage = Field(
        default="TRIAGED",
        description="Operational lifecycle stage persisted in SQLite.",
    )
    created_at_epoch: Optional[float] = Field(
        default=None,
        description="Unix epoch timestamp (seconds) when the incident was created.",
    )
    resolved_road_name: Optional[str] = Field(
        default=None,
        description="Real road/locality resolved from OSM Nominatim or corridor fallback.",
    )
    geo_source: Literal[
        "GOOGLE_PLACES_ROUTES",
        "LIVE_OSM_OVERPASS",
        "LIVE_OSRM_NOMINATIM",
        "STATIC_CORRIDOR_FALLBACK",
    ] = Field(
        default="STATIC_CORRIDOR_FALLBACK",
        description="Whether road/hospital/ETA telemetry came from Google Maps, live OSM Overpass+OSRM, or offline fallback.",
    )
    route_polyline: list[list[float]] = Field(
        default_factory=list,
        description="Ordered [lat, lon] coordinates from crash pin to selected trauma centre.",
    )
    heartbeat_timestamp_ist: Optional[str] = Field(
        default=None,
        description="Latest live hospital/telemetry heartbeat timestamp (IST).",
    )
    scene_eta_minutes: Optional[float] = Field(default=None, description="Ambulance to crash scene.")
    scene_eta_source: Optional[Literal["PRESET_BASE", "ASSUMED"]] = None
    scene_eta_base_name: Optional[str] = None
    hospital_arrival_minutes: Optional[float] = Field(
        default=None,
        description="Scene leg plus scene-to-hospital drive. Excludes time spent treating at the scene.",
    )
    live_scene_eta_seconds: Optional[int] = None
    live_eta_seconds: Optional[int] = Field(
        default=None,
        description="Seconds until hospital arrival, both legs included.",
    )
    geo_notice: Optional[str] = Field(default=None, description="Shown when a map lookup failed or is switched off.")
    demo_offline: bool = Field(default=False, description="DEMO_OFFLINE is on, so screens must not load map tiles.")
    bay_locked_at_ist: Optional[str] = Field(
        default=None,
        description="When the receiving ER acknowledged and locked its trauma bay.",
    )
    system_alerts: list[str] = Field(default_factory=list)


class IncidentSummary(BaseModel):
    """Compact queue record returned by GET /api/incidents."""

    incident_id: str
    scenario_key: Optional[str] = None
    corridor_id: str
    road_name: str
    iss_risk_tier: ISSRiskTier
    selected_hospital_name: str
    eta_minutes: Optional[float] = None
    peak_g_force: float
    speech_clarity_ratio: float = 0.78
    fallback_triggered: bool
    extrication_unit_dispatched: bool
    status_stage: StatusStage
    created_at_epoch: float
    triggered_at_ist: str
    edar_case_id: Optional[str] = None
    geo_source: str = "STATIC_CORRIDOR_FALLBACK"


class StageUpdateRequest(BaseModel):
    """Payload for PATCH /api/incidents/{incident_id}/stage."""

    status_stage: StatusStage


class BayLockRequest(BaseModel):
    """Payload for POST /api/incidents/{incident_id}/bay-lock."""

    locked: bool
