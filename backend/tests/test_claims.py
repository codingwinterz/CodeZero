"""The app, docs and demo scripts say only what the code does."""

import re
from pathlib import Path

import pytest

from app.engines.edar_compiler import compile_edar_police_report
from app.engines.legal_shield import generate_good_samaritan_pass
from app.engines.tpl_router import route_to_tpl_hospital

ROOT = Path(__file__).resolve().parents[2]
PRESET = "/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER"
TEXT_FILES = [
    p
    for pattern in ("README.md", "docs/*.md", "backend/app/**/*.py", "backend/benchmarks/*.py",
                    "frontend/src/**/*.ts*", "submission_assets/*.py", "submission_assets/*.html")
    for p in ROOT.glob(pattern)
]


def _hits(pattern: str) -> list[str]:
    rx = re.compile(pattern, re.IGNORECASE)
    return [
        f"{p.relative_to(ROOT)}:{n}: {line.strip()[:90]}"
        for p in TEXT_FILES
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if rx.search(line)
    ]


@pytest.mark.parametrize("pattern", [
    r"immunity", r"rule 12\b", r"CMVR 2020", r"protection certificate", r"protection pass", r"tamper",
    r"verification QR", r"Good Samaritan Rules,? 2020", r"MoRTH Rules 2020",
])
def test_no_overstated_legal_wording(pattern):
    assert _hits(pattern) == []


def test_receipt_cites_the_right_law_and_its_limits(client):
    receipt = client.post(PRESET).json()["good_samaritan_pass"]
    assert "Section 134A, Motor Vehicles Act 1988" in receipt["statute_reference"]
    assert "Rules 168-169" in receipt["statute_reference"] and "G.S.R. 594(E)" in receipt["statute_reference"]
    assert receipt["record_note"] == "A timestamped record of voluntary assistance. It is not a legal instrument."


def test_helper_identity_is_never_stored(client):
    body = client.post("/api/crash/trigger", json={
        "latitude": 12.96, "longitude": 79.95, "peak_g_force": 6, "vehicle_type": "Two-Wheeler",
        "good_samaritan_name": "Named Helper", "good_samaritan_phone": "+91-9999900000",
    })
    assert body.status_code == 200
    stored = client.get(f"/api/incidents/{body.json()['incident_id']}").text
    for text in (body.text, stored):
        assert "Named Helper" not in text and "9999900000" not in text


# --- B2: live and static wording ---

@pytest.mark.parametrize("pattern", [
    r"live ICU", r"verified 24/7", r"eliminat\w* secondary", r"lock\w* 24/7", r"24/7 CT lock", r"24/7 CT gantry",
    r"online\W+true", r"\"Live (Telemetry|Geolocation)\"", r"SQLite live sync",
])
def test_static_data_is_not_described_as_live(pattern):
    assert _hits(pattern) == []


@pytest.mark.parametrize("name", ["RightInspector", "CorridorMap", "ExplainDecisionPanel"])
def test_icu_numbers_are_labelled_simulated(name):
    text = (ROOT / f"frontend/src/components/{name}.tsx").read_text(encoding="utf-8")
    assert "ICU snapshot (simulated)" in text


def test_winner_text_names_its_data_source(client):
    winner = client.post(PRESET).json()["selected_hospital"]["selection_rationale"]
    assert "CT available per hospital data (preset demo data)" in winner


@pytest.mark.parametrize("source", ["UNVERIFIED", "PRESET_DATA"])
@pytest.mark.parametrize("eta", [5, 60])
def test_unverified_tier_is_never_a_trauma_centre(make_request, make_vitals, make_hospital, source, eta):
    claims_everything = make_hospital("MAP", eta, tpl_level="Unverified", capability_source=source)
    clinic = make_hospital("CLINIC", 6, capable=False)
    for tier in ("CRITICAL", "MODERATE"):
        d = route_to_tpl_hospital(make_request(), make_vitals(tier), [claims_everything, clinic])
        assert d.selected_hospital is None and d.transfer_target is None
        assert d.recommendation == "NO_CAPABLE_FACILITY"


def test_heartbeat_reports_no_hospital_status(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        frame = ws.receive_json()
    assert frame["type"] == "heartbeat"
    assert not {"online", "hospital_online", "hospitals", "icu_beds_available"} & set(frame)


# --- B3: constants and the eDAR draft ---

@pytest.mark.parametrize("pattern", [r"4,?200 min", r"cumulative_constable", r"filed in cctns", r"eDAR FILED",
                                     r"\bFile eDAR", r"42[- ]min", r"manual_time_saved_mins"])
def test_no_time_saving_or_filing_claims(pattern):
    assert _hits(pattern) == []


def test_manual_entry_time_is_a_named_assumption(client):
    from app.engines.edar_compiler import ASSUMED_MANUAL_ENTRY_MIN

    assert ASSUMED_MANUAL_ENTRY_MIN == 40
    assert client.post(PRESET).json()["edar_police_report"]["assumed_manual_entry_min"] == 40


def test_demo_draft_marks_every_non_live_field(client):
    edar = client.post(PRESET).json()["edar_police_report"]
    assert {"state_code", "police_station_jurisdiction", "corridor_highway_code", "highway_geometry_context",
            "sanjaya_blackspot_id", "highway_km_marker", "road_surface_and_weather", "gps_latitude",
            "impact_telemetry_peak_g", "receiving_trauma_centre"} <= set(edar["preset_fields"])
    assert "incident_timestamp_ist" not in edar["preset_fields"]


def test_crash_outside_the_corridors_is_unmapped_with_no_absurd_eta(client):
    body = client.post("/api/crash/trigger", json={
        "corridor_id": "NH-48_CHENNAI", "latitude": 34.15, "longitude": 77.58, "peak_g_force": 9,
        "vehicle_type": "Four-Wheeler-Car", "caller_transcript": "driver unconscious",
    }).json()
    edar = body["edar_police_report"]
    for field in ("state_code", "police_station_jurisdiction", "corridor_highway_code", "sanjaya_blackspot_id"):
        assert edar[field] == "Unmapped"
        assert field not in edar["preset_fields"]
    assert body["recommendation"] == "NO_CAPABLE_FACILITY" and body["selected_hospital"] is None
    assert all(h["eta_minutes"] < 120 for h in body["hospital_candidates"])


def test_missing_weather_is_not_counted_as_filled(make_request, make_vitals):
    request = make_request()
    edar = compile_edar_police_report(request, generate_good_samaritan_pass(request, "CZ-T"), make_vitals(), None, False)
    assert edar.road_surface_and_weather == "Not recorded" and edar.populated_field_count == 17


# --- B6: docs and demo assets ---

@pytest.mark.parametrize("pattern", [
    r"DisputeDesk", r"B\.Tech", r"Data Science", r"88 ?dB", r"94\.5", r"decibel", r"8\.0 ?G", r"Trauma Priority",
    r"CoERS TPL", r"min(ute)?s saved", r"QR\b", r"enriches Sanjaya", r"0 Transfers", r"transfer[- ]avoidance",
    r"avoiding a fatal", r"zero-latency",
])
def test_docs_and_demo_assets_match_the_code(pattern):
    assert _hits(pattern) == []


def test_readme_uses_the_agreed_rescue_and_tier_wording():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "VEERA-type heavy rescue for heavy trucks or reported entrapment, never G-force alone (our rule)" in text
    assert "our tiers, modelled on CoERS preparedness scoring" in text
    assert "B.E Computer Science & Engineering" in text
    assert "synthetic, partly circular check, not clinical evidence" in text
