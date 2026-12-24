from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.engines.geo_live import haversine_km
from app.models.schemas import (
    CrashTriggerRequest,
    EDARPoliceReport,
    GoodSamaritanPass,
    HospitalCandidate,
    ParamedicVitals,
)

IST = timezone(timedelta(hours=5, minutes=30))

# Assumption, not a measurement: how long an officer takes to type one report by hand.
ASSUMED_MANUAL_ENTRY_MIN = 40

CORRIDOR_EDAR_CONTEXT: dict[str, dict[str, str]] = {
    "NH-48_CHENNAI": {
        "state_code": "TN",
        "police_station_jurisdiction": "Sriperumbudur Traffic & Highway Police Station (Kanchipuram District)",
        "corridor_highway_code": "NH-48 (Chennai–Bengaluru Golden Quadrilateral)",
        "highway_geometry_context": (
            "6-lane divided National Highway with grade-separated flyover merge, "
            "industrial freight access ramp, and high-speed weaving zone"
        ),
        "sanjaya_blackspot_id": "SANJAYA-TN-NH48-BS014",
    },
    "NH-16_ODISHA": {
        "state_code": "OD",
        "police_station_jurisdiction": "Khordha Sadar Highway Traffic Police Station (Khordha District)",
        "corridor_highway_code": "NH-16 (Kolkata–Chennai East Coast Freight Corridor)",
        "highway_geometry_context": (
            "4-lane divided National Highway freight corridor with at-grade median opening, "
            "heavy commercial lay-by, and low-visibility sweeping curve"
        ),
        "sanjaya_blackspot_id": "SANJAYA-OD-NH16-BS029",
    },
}


# Corridor details describe one stretch of road, so they only apply to crashes near it.
CORRIDOR_CENTRES = {"NH-48_CHENNAI": (12.9675, 79.9419), "NH-16_ODISHA": (20.1825, 85.6164)}
CORRIDOR_RADIUS_KM = 40.0
UNMAPPED = "Unmapped"
NOT_RECORDED = "Not recorded"
OUTSIDE_CORRIDOR = {
    "state_code": UNMAPPED,
    "police_station_jurisdiction": UNMAPPED,
    "corridor_highway_code": UNMAPPED,
    "highway_geometry_context": UNMAPPED,
    "sanjaya_blackspot_id": UNMAPPED,
}

SEVERITY_LABELS = {
    "CRITICAL": "Grievous, life-threatening",
    "HIGH": "Grievous",
    "MODERATE": "Minor, needs hospital care",
    "LOW": "Minor",
}


# Fields the demo scenarios supply as fixed text or numbers.
DEMO_INPUT_FIELDS = [
    "highway_km_marker",
    "gps_latitude",
    "gps_longitude",
    "road_surface_and_weather",
    "vehicle_involvement_type",
    "impact_telemetry_peak_g",
]


def _preset_fields(
    request: CrashTriggerRequest, near_corridor: bool, hospital: Optional[HospitalCandidate]
) -> list[str]:
    """Names of draft fields that come from bundled demo data."""
    fields = [*OUTSIDE_CORRIDOR, "sanjaya_blackspot_flag"] if near_corridor else []
    if (request.scenario_id or "").startswith("SCENARIO_"):
        fields += DEMO_INPUT_FIELDS
    if hospital and hospital.capability_source == "PRESET_DATA":
        fields.append("receiving_trauma_centre")
    return fields


def _near_corridor(request: CrashTriggerRequest) -> bool:
    centre = CORRIDOR_CENTRES[request.corridor_id]
    return haversine_km(request.latitude, request.longitude, *centre) <= CORRIDOR_RADIUS_KM


def _classify_collision_mechanism(request: CrashTriggerRequest) -> str:
    vtype = request.vehicle_type.lower()
    if "truck" in vtype or "heavy" in vtype:
        return "High-Energy Heavy Commercial Collision with Cabin Intrusion / Entrapment"
    if request.rollover_detected and ("two-wheeler" in vtype or "bike" in vtype):
        return "High-Speed Two-Wheeler Rollover & Rider Ejection"
    if request.rollover_detected:
        return "Multi-Axis Vehicle Rollover & High-G Deceleration"
    return f"High-Energy Impact Telemetry ({request.vehicle_type})"


def compile_edar_police_report(
    request: CrashTriggerRequest,
    good_samaritan_pass: GoodSamaritanPass,
    vitals: ParamedicVitals,
    selected_hospital: Optional[HospitalCandidate],
    extrication_dispatched: bool,
) -> EDARPoliceReport:
    """
    Draft an 18-field iRAD / eDAR-style crash report. Nothing is sent anywhere.
    Corridor details and blackspot IDs are bundled demo values, listed in preset_fields.
    """
    now_ist = datetime.now(IST)
    near_corridor = _near_corridor(request)
    context = CORRIDOR_EDAR_CONTEXT[request.corridor_id] if near_corridor else OUTSIDE_CORRIDOR

    state_code = context["state_code"]
    edar_case_id = f"eDAR-{state_code if near_corridor else 'XX'}-{now_ist.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    km_marker = (
        request.highway_km_marker or f"GPS {request.latitude:.5f}, {request.longitude:.5f} (road name unknown)"
    )

    severity_label = (
        f"{SEVERITY_LABELS[vitals.iss_risk_tier]} (provisional, from triage tier {vitals.iss_risk_tier}, "
        f"est. ISS {vitals.estimated_iss_score}, GCS {vitals.consciousness_gcs})"
    )

    # The blackspot ID is extra to the 18 fields, so it is not counted.
    unfilled = sum(v == UNMAPPED for k, v in context.items() if k != "sanjaya_blackspot_id")
    unfilled += request.weather_condition == NOT_RECORDED

    return EDARPoliceReport(
        edar_case_id=edar_case_id,
        incident_timestamp_ist=now_ist.isoformat(timespec="seconds"),
        state_code=state_code,
        police_station_jurisdiction=context["police_station_jurisdiction"],
        corridor_highway_code=context["corridor_highway_code"],
        highway_km_marker=km_marker,
        gps_latitude=request.latitude,
        gps_longitude=request.longitude,
        highway_geometry_context=context["highway_geometry_context"],
        road_surface_and_weather=request.weather_condition,
        vehicle_involvement_type=request.vehicle_type,
        collision_mechanism=_classify_collision_mechanism(request),
        impact_telemetry_peak_g=request.peak_g_force,
        injury_severity_classification=severity_label,
        receiving_trauma_centre=(
            f"{selected_hospital.name} ({selected_hospital.tpl_level})"
            if selected_hospital
            else "Not assigned (no verified trauma-capable facility found)"
        ),
        good_samaritan_certificate_ref=good_samaritan_pass.certificate_id,
        sanjaya_blackspot_flag=near_corridor,
        extrication_and_rescue_flag=extrication_dispatched,
        sanjaya_blackspot_id=context["sanjaya_blackspot_id"],
        assumed_manual_entry_min=ASSUMED_MANUAL_ENTRY_MIN,
        preset_fields=_preset_fields(request, near_corridor, selected_hospital),
        populated_field_count=18 - unfilled,
        irad_sync_status="DRAFT_NOT_SENT",
    )
