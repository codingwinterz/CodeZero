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

CORRIDOR_EDAR_CONTEXT: dict[str, dict[str, str]] = {
    "NH-48_CHENNAI": {
        "state_code": "TN",
        "police_station_jurisdiction": "Sriperumbudur Traffic & Highway Police Station (Kanchipuram District)",
        "corridor_highway_code": "NH-48 (Chennai–Bengaluru Golden Quadrilateral)",
        "default_km_marker": "NH-48 KM 38.4, Sriperumbudur Flyover Approach",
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
        "default_km_marker": "NH-16 KM 27.8, Khordha Bypass Blackspot",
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
NOT_DETERMINED = "Not determined"
OUTSIDE_CORRIDOR = {
    "state_code": NOT_DETERMINED,
    "police_station_jurisdiction": NOT_DETERMINED,
    "corridor_highway_code": NOT_DETERMINED,
    "default_km_marker": NOT_DETERMINED,
    "highway_geometry_context": NOT_DETERMINED,
    "sanjaya_blackspot_id": "None on file",
}

SEVERITY_LABELS = {
    "CRITICAL": "Grievous, life-threatening",
    "HIGH": "Grievous",
    "MODERATE": "Minor, needs hospital care",
    "LOW": "Minor",
}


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
    Auto-populate an 18-field iRAD / eDAR digital police crash packet with GPS pin,
    highway geometry context, impact telemetry, and Sanjaya blackspot telemetry.
    Logs manual_time_saved_mins = 42.
    """
    now_ist = datetime.now(IST)
    near_corridor = _near_corridor(request)
    context = CORRIDOR_EDAR_CONTEXT[request.corridor_id] if near_corridor else OUTSIDE_CORRIDOR

    state_code = context["state_code"]
    edar_case_id = f"eDAR-{state_code if near_corridor else 'XX'}-{now_ist.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    km_marker = request.highway_km_marker or context["default_km_marker"]

    severity_label = (
        f"{SEVERITY_LABELS[vitals.iss_risk_tier]} (provisional, from triage tier {vitals.iss_risk_tier}, "
        f"est. ISS {vitals.estimated_iss_score}, GCS {vitals.consciousness_gcs})"
    )

    undetermined = [
        state_code,
        context["police_station_jurisdiction"],
        context["corridor_highway_code"],
        km_marker,
        context["highway_geometry_context"],
    ].count(NOT_DETERMINED)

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
        manual_time_saved_mins=42,
        populated_field_count=18 - undetermined,
        irad_sync_status="DRAFT_NOT_SENT",
    )
