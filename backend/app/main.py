from __future__ import annotations

import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.db import (
    get_incident,
    init_db,
    list_incidents,
    save_incident,
    update_incident_stage,
)
from app.engines.edar_compiler import compile_edar_police_report
from app.engines.geo_live import resolve_live_geo_and_routes, search_location_india
from app.engines.legal_shield import generate_good_samaritan_pass, get_ist_timestamp
from app.engines.scene_eta import estimate_scene_leg
from app.engines.tpl_router import TPLRoutingDecision, load_corridor_hospitals, route_to_tpl_hospital
from app.engines.voice_triage import extract_paramedic_vitals
from app.models.schemas import (
    BayLockRequest,
    CodeZeroState,
    CrashTriggerRequest,
    IncidentSummary,
    StageUpdateRequest,
)

BENCHMARK_JSON_PATH = Path(__file__).resolve().parent.parent / "benchmarks" / "eval_results.json"


class ConnectionManager:
    """Manages live WebSocket subscribers for real-time CodeZero command-center updates."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast_json(self, payload: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for connection in list(self.active_connections):
            try:
                await connection.send_json(payload)
            except Exception:
                stale.append(connection)
        for dead_conn in stale:
            self.disconnect(dead_conn)

    async def broadcast_state(self, state: CodeZeroState) -> None:
        await self.broadcast_json(_with_live_etas(state).model_dump(mode="json"))


manager = ConnectionManager()
current_state: CodeZeroState = CodeZeroState()
# Incidents from before this moment stay in SQLite but are not shown. Moves forward on start and on reset.
session_started_epoch: float = 0.0


def _start_clean_session() -> None:
    global current_state, session_started_epoch
    current_state = CodeZeroState()
    session_started_epoch = time.time()


def _live_eta_seconds(state: CodeZeroState, total_minutes: float | None) -> int | None:
    """Seconds left of a leg that started counting when the incident was triggered."""
    if total_minutes is None:
        return None
    elapsed = max(0.0, time.time() - state.created_at_epoch) if state.created_at_epoch else 0.0
    return max(0, round(total_minutes * 60 - elapsed))


def _with_live_etas(state: CodeZeroState) -> CodeZeroState:
    return state.model_copy(
        update={
            "live_scene_eta_seconds": _live_eta_seconds(state, state.scene_eta_minutes),
            "live_eta_seconds": _live_eta_seconds(state, state.hospital_arrival_minutes),
        }
    )


async def _heartbeat_loop() -> None:
    """Broadcast ETA ticks and the incident queue every 2 seconds."""
    while True:
        await asyncio.sleep(2.0)
        if not manager.active_connections:
            continue
        ts_ist = get_ist_timestamp()
        live = _with_live_etas(current_state)
        queue = [item.model_dump(mode="json") for item in list_incidents(limit=30, since_epoch=session_started_epoch)]
        await manager.broadcast_json(
            {
                "type": "heartbeat",
                "timestamp_ist": ts_ist,
                "active_incident_id": current_state.incident_id,
                "live_scene_eta_seconds": live.live_scene_eta_seconds,
                "live_eta_seconds": live.live_eta_seconds,
                "incidents": queue,
            }
        )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _start_clean_session()
    heartbeat_task = asyncio.create_task(_heartbeat_loop())
    try:
        yield
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="CodeZero Emergency Trauma Orchestration API",
    description=(
        "IIT Madras Road Safety Innovation Challenge & Hackathon 2027 "
        "(Theme 03: Emergency Care That Saves Crash Victims) — "
        "Good Samaritan Legal Shield, Multilingual Acoustic/Kinematic Triage, "
        "CoERS TPL Trauma Routing, Live OSRM/Nominatim Geolocation, SQLite Persistence, "
        "and 18-Field iRAD/eDAR Police Auto-Compilation."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


SCENARIO_PRESETS: dict[str, CrashTriggerRequest] = {
    "SCENARIO_1_NH48_TWO_WHEELER": CrashTriggerRequest(
        corridor_id="NH-48_CHENNAI",
        latitude=12.9675,
        longitude=79.9419,
        peak_g_force=7.4,
        vehicle_type="Two-Wheeler",
        rollover_detected=True,
        caller_language="Tamil",
        caller_transcript=(
            "ஐயோ! ஸ்ரீபெரும்புதூர் NH-48 பாலம் அருகே பைக் விபத்து! "
            "ஒருவர் கீழே விழுந்து தலையில் பலத்த ரத்தம் வருகிறது, மயக்கமாக இருக்கிறார்!"
        ),
        paramedic_transcript=(
            "Male ~28, GCS 8, severe head bleed, suspected femur fracture, BP 88/54"
        ),
        speech_clarity_ratio=0.84,
        good_samaritan_name="Karthik Subramanian (Passing Commuter)",
        good_samaritan_phone="+91-98XXX-XX412",
        highway_km_marker="NH-48 KM 38.4, Sriperumbudur Flyover Approach",
        weather_condition="Clear Night — High-Speed Highway Corridor",
        scenario_id="SCENARIO_1_NH48_TWO_WHEELER",
    ),
    "SCENARIO_2_NH16_TRUCK_ENTRAPMENT": CrashTriggerRequest(
        corridor_id="NH-16_ODISHA",
        latitude=20.1825,
        longitude=85.6164,
        peak_g_force=9.1,
        vehicle_type="Heavy-Truck-Collision",
        rollover_detected=False,
        caller_language="Odia",
        caller_transcript=(
            "ହେଲୋ 108! ଖୋର୍ଦ୍ଧା NH-16 ରେ ବଡ଼ ଟ୍ରକ୍ ଧକ୍କା ହୋଇଛି! "
            "ଡ୍ରାଇଭର କ୍ୟାବିନ ଭିତରେ ଫସି ରହିଛନ୍ତି, ଛାତିରେ ଗଭୀର ଆଘାତ ଅଛି!"
        ),
        paramedic_transcript=(
            "Male ~42, GCS 10, steering column entrapment, suspected thoracic crush injury "
            "and pelvic fracture, severe bleeding, BP 84/50"
        ),
        speech_clarity_ratio=0.68,
        good_samaritan_name="Debasis Mohanty (Highway Bystander)",
        good_samaritan_phone="+91-94XXX-XX819",
        highway_km_marker="NH-16 KM 27.8, Khordha Bypass Blackspot",
        weather_condition="Humid Overcast — Heavy Freight Traffic",
        scenario_id="SCENARIO_2_NH16_TRUCK_ENTRAPMENT",
    ),
    "SCENARIO_3_HIGH_NOISE_FAILURE_FALLBACK": CrashTriggerRequest(
        corridor_id="NH-48_CHENNAI",
        latitude=12.9788,
        longitude=79.9612,
        peak_g_force=6.9,
        vehicle_type="Two-Wheeler",
        rollover_detected=True,
        caller_language="Tamil",
        caller_transcript=(
            "[LOW SPEECH-BAND CLARITY — MONSOON & HIGHWAY TRAFFIC] ...விபத்து... "
            "[UNINTELLIGIBLE STATIC] ...ரத்தம்... [SWITCH TO 1-TAP VISUAL ICONS]"
        ),
        paramedic_transcript=(
            "[LOW SPEECH CLARITY] ...GCS ... [HIGHWAY NOISE MASKED] ...BP ..."
        ),
        speech_clarity_ratio=0.18,
        good_samaritan_name="Priya Sundaram (Good Samaritan)",
        good_samaritan_phone="+91-97XXX-XX205",
        highway_km_marker="NH-48 KM 34.1, Irungattukottai Industrial Curve",
        weather_condition="Heavy Monsoon Downpour + Dense Highway Traffic",
        scenario_id="SCENARIO_3_HIGH_NOISE_FAILURE_FALLBACK",
    ),
}


def _build_system_alerts(
    request: CrashTriggerRequest,
    state_vitals_fallback: bool,
    routing: TPLRoutingDecision,
    geo_source: str,
) -> list[str]:
    alerts: list[str] = [
        f"Good Samaritan Protection Certificate (MVA 2019 Sec. 134A) issued for {request.corridor_id}."
    ]
    if geo_source == "GOOGLE_PLACES_ROUTES":
        alerts.append("Live Google Places + Directions hospital discovery fused into CoERS TPL routing.")
    elif geo_source == "LIVE_OSM_OVERPASS":
        alerts.append("Live OpenStreetMap Overpass + OSRM nationwide hospital discovery fused into TPL routing.")
    elif geo_source == "LIVE_OSRM_NOMINATIM":
        alerts.append("Live OpenStreetMap Nominatim + OSRM driving route telemetry fused into TPL routing.")
    if state_vitals_fallback:
        alerts.append(
            f"DUAL-MODE FALLBACK: Speech-band clarity {int(round(request.speech_clarity_ratio * 100))}% < 35%. "
            "1-Tap Visual Emergency Icons recommended; kinematic G-force triage active (confidence 0.54)."
        )
    alerts.extend(r.message for r in routing.decision_reasons)
    bypassed = [h.name for h in routing.hospital_candidates if h.status == "REJECTED"]
    if bypassed and routing.recommendation == "DIRECT_TO_TRAUMA_CENTRE" and routing.selected_hospital:
        alerts.append(f"Bypassed {', '.join(bypassed)} (no CT or ICU bed); going to {routing.selected_hospital.name}.")
    alerts.append(
        "18-field iRAD/eDAR digital police crash packet auto-compiled (Sanjaya blackspot flagged; 42 mins saved)."
    )
    return alerts


async def _execute_crash_pipeline(
    request: CrashTriggerRequest,
    scenario_key: str | None = None,
) -> CodeZeroState:
    global current_state

    init_db()
    created_at_epoch = time.time()
    triggered_at_ist = get_ist_timestamp()
    incident_id = f"CZ-{request.corridor_id.split('_')[0]}-{uuid.uuid4().hex[:6].upper()}"

    # Optional live Nominatim + OSRM enrichment for custom/map-click coordinates (strict 1.5s timeout)
    base_candidates = load_corridor_hospitals(request.corridor_id)
    enable_live_geo = (scenario_key or "") not in SCENARIO_PRESETS
    geo_enrichment = await resolve_live_geo_and_routes(
        request=request,
        candidates=base_candidates,
        enable_live_lookup=enable_live_geo,
    )

    effective_request = (
        request.model_copy(update={"highway_km_marker": geo_enrichment.resolved_road_name})
        if geo_enrichment.resolved_road_name
        else request
    )

    # Core 4-engine decision timing (matches benchmark engine measurement)
    pipeline_t0 = time.perf_counter()

    # 1. Legal Shield: Good Samaritan Protection Pass (MVA 2019 - Section 134A)
    gs_pass = generate_good_samaritan_pass(request=effective_request, incident_id=incident_id)

    # 2. Voice & Kinematic Triage Engine
    vitals = extract_paramedic_vitals(request=effective_request)

    scene_leg = estimate_scene_leg(effective_request)

    # 3. CoERS TPL Trauma Router + Extrication + 4-Item ER Pre-Arrival Checklist
    routing = route_to_tpl_hospital(
        request=effective_request,
        vitals=vitals,
        override_candidates=geo_enrichment.updated_candidates,
        scene_eta_min=scene_leg.minutes,
    )

    # 4. 18-Field iRAD/eDAR Police Report Compiler
    edar_report = compile_edar_police_report(
        request=effective_request,
        good_samaritan_pass=gs_pass,
        vitals=vitals,
        selected_hospital=routing.selected_hospital,
        extrication_dispatched=routing.extrication_unit_dispatched,
    )

    pipeline_latency_ms = round((time.perf_counter() - pipeline_t0) * 1000.0, 3)

    alerts = _build_system_alerts(
        request=effective_request,
        state_vitals_fallback=vitals.fallback_triggered,
        routing=routing,
        geo_source=geo_enrichment.geo_source,
    )

    selected = routing.selected_hospital
    route_polyline = geo_enrichment.polylines_by_hospital.get(selected.hospital_id, []) if selected else []

    new_state = CodeZeroState(
        incident_active=True,
        incident_id=incident_id,
        scenario_key=scenario_key or request.scenario_id,
        triggered_at_ist=triggered_at_ist,
        corridor_id=request.corridor_id,
        crash_input=effective_request,
        good_samaritan_pass=gs_pass,
        paramedic_vitals=vitals,
        selected_hospital=routing.selected_hospital,
        hospital_candidates=routing.hospital_candidates,
        recommendation=routing.recommendation,
        transfer_target=routing.transfer_target,
        decision_reasons=routing.decision_reasons,
        max_bypass_minutes=routing.max_bypass_minutes,
        extrication_unit_dispatched=routing.extrication_unit_dispatched,
        extrication_reason=routing.extrication_reason,
        er_prep_checklist=routing.er_prep_checklist,
        edar_police_report=edar_report,
        golden_hour_target_mins=60,
        projected_door_to_ct_mins=routing.projected_door_to_ct_mins,
        pipeline_latency_ms=pipeline_latency_ms,
        status_stage="AMBULANCE_EN_ROUTE",
        created_at_epoch=created_at_epoch,
        resolved_road_name=geo_enrichment.resolved_road_name or edar_report.highway_km_marker,
        geo_source=geo_enrichment.geo_source,
        route_polyline=route_polyline,
        heartbeat_timestamp_ist=triggered_at_ist,
        scene_eta_minutes=scene_leg.minutes,
        scene_eta_source=scene_leg.source,
        scene_eta_base_name=scene_leg.base_name,
        hospital_arrival_minutes=round(scene_leg.minutes + selected.eta_minutes, 1) if selected else None,
        system_alerts=alerts,
    )

    save_incident(new_state)
    current_state = new_state
    await manager.broadcast_state(current_state)
    return _with_live_etas(current_state)


@app.get("/api/health")
async def health_check() -> dict[str, Any]:
    """Liveness and capabilities endpoint."""
    init_db()
    return {
        "status": "ok",
        "service": "codezero-backend",
        "version": app.version,
        "timestamp_ist": get_ist_timestamp(),
        "incident_active": current_state.incident_active,
        "persisted_incidents": len(list_incidents(limit=100, since_epoch=session_started_epoch)),
        "active_ws_connections": len(manager.active_connections),
        "supported_corridors": ["NH-48_CHENNAI", "NH-16_ODISHA"],
        "available_scenarios": list(SCENARIO_PRESETS.keys()),
    }


@app.get("/api/state", response_model=CodeZeroState)
async def get_state() -> CodeZeroState:
    """Return the latest orchestrated CodeZero incident state."""
    return _with_live_etas(current_state)


@app.get("/api/incidents", response_model=list[IncidentSummary])
async def get_incidents_queue(limit: int = 50) -> list[IncidentSummary]:
    """Return persisted incidents ordered newest-first from SQLite."""
    init_db()
    return list_incidents(limit=min(max(limit, 1), 200), since_epoch=session_started_epoch)


@app.get("/api/incidents/{incident_id}", response_model=CodeZeroState)
async def get_incident_by_id(incident_id: str, activate: bool = False) -> CodeZeroState:
    """Retrieve a persisted incident by ID and optionally make it the active workbench incident."""
    global current_state
    init_db()
    state = get_incident(incident_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    if activate:
        current_state = state
        await manager.broadcast_state(current_state)
    return _with_live_etas(state)


@app.patch("/api/incidents/{incident_id}/stage", response_model=CodeZeroState)
async def patch_incident_stage(incident_id: str, body: StageUpdateRequest) -> CodeZeroState:
    """Update operational lifecycle stage for an incident in SQLite and broadcast to clients."""
    global current_state
    init_db()
    updated = update_incident_stage(incident_id, body.status_stage)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    if current_state.incident_id == incident_id:
        current_state = updated
        await manager.broadcast_state(current_state)
    return updated


@app.post("/api/incidents/{incident_id}/bay-lock", response_model=CodeZeroState)
async def set_bay_lock(incident_id: str, body: BayLockRequest) -> CodeZeroState:
    """Record that the receiving ER locked (or released) its trauma bay and tell every connected screen."""
    global current_state
    state = get_incident(incident_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    if state.selected_hospital is None:
        raise HTTPException(status_code=409, detail="No hospital is assigned to this incident.")
    updated = state.model_copy(update={"bay_locked_at_ist": get_ist_timestamp() if body.locked else None})
    save_incident(updated)
    if current_state.incident_id == incident_id:
        current_state = updated
        await manager.broadcast_state(current_state)
    return _with_live_etas(updated)


@app.post("/api/demo/reset", response_model=CodeZeroState)
async def reset_demo() -> CodeZeroState:
    """Clear every screen and the queue. Stored incidents are hidden, not deleted."""
    _start_clean_session()
    await manager.broadcast_state(current_state)
    return current_state


@app.get("/api/geo/search")
async def geo_search(q: str) -> dict[str, Any]:
    """Forward-geocode any Indian city, locality, or highway for the interactive map search bar."""
    result = await search_location_india(q)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Location '{q}' not found in India.")
    lat, lon = result["latitude"], result["longitude"]
    dist_nh48 = ((lat - 12.97) ** 2 + (lon - 79.95) ** 2) ** 0.5
    dist_nh16 = ((lat - 20.20) ** 2 + (lon - 85.68) ** 2) ** 0.5
    result["corridor_id"] = "NH-16_ODISHA" if dist_nh16 < dist_nh48 else "NH-48_CHENNAI"
    return result


@app.get("/api/benchmarks")
async def get_benchmarks() -> dict[str, Any]:
    """Serve the latest 100-dispatch benchmark summary for the UI metrics view."""
    if not BENCHMARK_JSON_PATH.exists():
        raise HTTPException(status_code=404, detail="Benchmark results not generated yet.")
    payload = json.loads(BENCHMARK_JSON_PATH.read_text(encoding="utf-8"))
    return {"meta": payload.get("meta", {}), "summary": payload.get("summary", {})}


@app.post("/api/crash/trigger", response_model=CodeZeroState)
async def trigger_crash(request: CrashTriggerRequest) -> CodeZeroState:
    """Trigger a live crash emergency workflow from custom telemetry, map click, or voice update."""
    return await _execute_crash_pipeline(request=request, scenario_key=request.scenario_id)


@app.post("/api/crash/scenario/{scenario_key}", response_model=CodeZeroState)
async def trigger_scenario(scenario_key: str) -> CodeZeroState:
    """Trigger one of the 3 built-in deterministic hackathon demo scenarios."""
    preset = SCENARIO_PRESETS.get(scenario_key)
    if preset is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": f"Unknown scenario_key '{scenario_key}'.",
                "available_scenarios": list(SCENARIO_PRESETS.keys()),
            },
        )
    return await _execute_crash_pipeline(request=preset, scenario_key=scenario_key)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Real-time state + 2s heartbeat broadcast socket for command center & hospital dashboards."""
    await manager.connect(websocket)
    try:
        await websocket.send_json(_with_live_etas(current_state).model_dump(mode="json"))
        while True:
            incoming = await websocket.receive_text()
            if incoming.strip().lower() == "ping":
                await websocket.send_json({"type": "pong", "timestamp_ist": get_ist_timestamp()})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
