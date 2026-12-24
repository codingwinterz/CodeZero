"""E: logged lookup failures, offline mode, input limits, rate limit and allowed origins."""

import asyncio
import logging
import time

import httpx
import pytest
from starlette.websockets import WebSocketDisconnect

from app import config
from app.engines import geo_live
from app.engines.voice_triage import extract_paramedic_vitals
from app.models.schemas import CrashTriggerRequest

NEAR_PRESETS = {"latitude": 12.96, "longitude": 79.95, "peak_g_force": 7.0, "vehicle_type": "Two-Wheeler",
                "caller_transcript": "unconscious", "scenario_id": "MAP_CLICK"}
PRESET = "/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER"
EVIL = {"Origin": "http://evil.example"}


@pytest.fixture
def no_network(monkeypatch):
    """Every outbound request fails, and is counted."""
    calls = []

    async def refuse(self, request, **kwargs):
        calls.append(str(request.url))
        raise httpx.ConnectError(f"no route to {request.url}", request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)
    return calls


def _resolve():
    request = CrashTriggerRequest(**NEAR_PRESETS)
    from app.engines.tpl_router import load_corridor_hospitals
    return asyncio.run(geo_live.resolve_live_geo_and_routes(request, load_corridor_hospitals(request.corridor_id)))


def test_lookup_failure_is_logged_and_shown(no_network, caplog, monkeypatch):
    monkeypatch.setattr(geo_live, "NOMINATIM_PACING_S", 0)
    with caplog.at_level(logging.WARNING):
        result = _resolve()
    assert result.geo_source == "STATIC_CORRIDOR_FALLBACK"
    assert "offline, using preset data" in result.notice.lower()
    assert result.updated_candidates
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "ConnectError" in logged and "OSRM" in logged


def test_api_key_never_reaches_the_log(no_network, caplog, monkeypatch):
    monkeypatch.setattr(geo_live, "NOMINATIM_PACING_S", 0)
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "SECRET-KEY-123")
    with caplog.at_level(logging.DEBUG):
        _resolve()
    assert any("SECRET-KEY-123" in url for url in no_network)
    assert "SECRET-KEY-123" not in caplog.text


def test_slow_lookup_is_cut_off(no_network, monkeypatch):
    async def slow(*a, **k):
        await asyncio.sleep(30)

    monkeypatch.setattr(geo_live, "DISCOVERY_DEADLINE_S", 0.1)
    monkeypatch.setattr(geo_live, "_discover_overpass_hospitals", slow)
    t0 = time.perf_counter()
    result = _resolve()
    assert time.perf_counter() - t0 < 3
    assert result.updated_candidates and result.notice


def test_offline_mode_makes_no_calls(client, no_network, monkeypatch):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    body = client.post("/api/crash/trigger", json=NEAR_PRESETS).json()
    assert no_network == []
    assert body["selected_hospital"]["name"].startswith("Saveetha")
    assert body["selected_hospital"]["eta_source"] == "ESTIMATE"
    assert "offline" in body["geo_notice"].lower()
    assert body["demo_offline"] is True and client.get("/api/state").json()["demo_offline"] is True
    assert client.get("/api/geo/search", params={"q": "Guindy"}).json()["source"] == "STATIC_CORRIDOR_FALLBACK"
    assert client.get("/api/geo/search", params={"q": "Leh"}).status_code == 404
    assert no_network == []


def test_presets_carry_no_warning(client):
    assert client.post(PRESET).json()["geo_notice"] is None


@pytest.mark.parametrize("field", ["caller_transcript", "paramedic_transcript", "vehicle_type",
                                   "highway_km_marker", "weather_condition",
                                   "caller_language", "scenario_id"])
def test_oversized_text_is_rejected(client, field):
    assert client.post("/api/crash/trigger", json={**NEAR_PRESETS, field: "x" * 5000}).status_code == 422


def test_oversized_lists_and_queries_are_rejected(client):
    for icons in (["x"] * 50, ["x" * 500]):
        assert client.post("/api/crash/trigger", json={**NEAR_PRESETS, "visual_triage_icons": icons}).status_code == 422
    assert client.get("/api/geo/search", params={"q": "x" * 500}).status_code == 422


def test_rate_limit_covers_every_state_change_but_not_reads(client, monkeypatch):
    monkeypatch.setenv("CODEZERO_RATE_LIMIT_PER_MIN", "3")
    iid = client.post(PRESET).json()["incident_id"]
    client.post("/api/demo/reset"), client.post(f"/api/incidents/{iid}/bay-lock", json={"locked": True})
    assert client.post(PRESET).status_code == 429
    assert client.get(f"/api/incidents/{iid}").status_code == 200
    assert client.get("/api/state").status_code == 200


def test_only_demo_origins_may_change_state(client, monkeypatch):
    iid = client.post(PRESET).json()["incident_id"]
    assert client.post(PRESET, headers=EVIL).status_code == 403
    assert "access-control-allow-origin" not in client.get("/api/state", headers=EVIL).headers
    ok = client.post(PRESET, headers={"Origin": "http://localhost:5173"})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    lan = {"Origin": "http://192.168.1.20:5173", "Host": "192.168.1.20:5173"}
    assert client.post(PRESET, headers=lan).status_code == 200


def test_opening_an_incident_changes_nothing_for_other_screens(client):
    old = client.post(PRESET).json()["incident_id"]
    current = client.post("/api/crash/scenario/SCENARIO_2_NH16_TRUCK_ENTRAPMENT").json()["incident_id"]
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["incident_id"] == current
        assert client.get(f"/api/incidents/{old}?activate=true").json()["incident_id"] == old
        frame = ws.receive_json()
        assert frame["type"] == "heartbeat" and frame["active_incident_id"] == current
    assert client.get("/api/state").json()["incident_id"] == current


def test_cors_never_uses_a_wildcard_or_credentials(client, monkeypatch):
    ok = client.get("/api/state", headers={"Origin": "http://localhost:5173"}).headers
    assert ok["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in ok
    assert "*" not in config.allowed_origins()
    monkeypatch.setenv("CODEZERO_ALLOWED_ORIGINS", "https://demo.example")
    assert config.allowed_origins() == ["https://demo.example"]


def test_websocket_checks_the_origin(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers=EVIL) as ws:
            ws.receive_json()
    with client.websocket_connect("/ws", headers={"Origin": "http://localhost:5173"}) as ws:
        assert "incident_active" in ws.receive_json()


def test_stage_change_keeps_the_countdown(client):
    iid = client.post(PRESET).json()["incident_id"]
    r = client.patch(f"/api/incidents/{iid}/stage", json={"status_stage": "ER_WARM_READY"})
    assert r.json()["live_eta_seconds"] > 0


@pytest.mark.parametrize("bp, expected", [("184/90", False), ("88/54", True), ("72/40", True)])
def test_transfusion_protocol_follows_systolic_pressure(make_request, make_hospital, bp, expected):
    from app.engines.tpl_router import route_to_tpl_hospital

    request = make_request(paramedic_transcript=f"Male ~40, GCS 8, suspected femur fracture, BP {bp}")
    d = route_to_tpl_hospital(request, extract_paramedic_vitals(request), [make_hospital("APEX", 10)])
    blood = next(i for i in d.er_prep_checklist if i.item_id == "ER-CHK-02")
    assert ("Massive Transfusion" in blood.action) is expected
