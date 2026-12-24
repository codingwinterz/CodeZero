"""B: ambulance-to-scene leg is modelled, labelled and added to hospital arrival."""

import json
import time

import pytest

from app import main
from app.engines import scene_eta
from tests.test_api import DELHI


def test_default_is_a_labelled_assumption(make_request):
    leg = scene_eta.estimate_scene_leg(make_request())
    assert leg.minutes == 10
    assert leg.source == "ASSUMED"


def test_env_override_is_still_labelled_assumed(make_request, monkeypatch):
    monkeypatch.setenv("CODEZERO_SCENE_ETA_MIN", "7")
    leg = scene_eta.estimate_scene_leg(make_request())
    assert (leg.minutes, leg.source) == (7, "ASSUMED")


@pytest.fixture
def bases(tmp_path, monkeypatch):
    path = tmp_path / "bases.json"
    path.write_text(json.dumps({"NH-48_CHENNAI": [
        {"name": "Far base", "latitude": 13.10, "longitude": 80.10},
        {"name": "Near base", "latitude": 12.99, "longitude": 79.96},
    ]}))
    monkeypatch.setattr(scene_eta, "BASES_PATH", path)


def test_nearest_preset_base_is_used(make_request, bases):
    leg = scene_eta.estimate_scene_leg(make_request())
    assert leg.source == "PRESET_BASE"
    assert leg.base_name == "Near base"
    assert 3 <= leg.minutes < 10


def test_base_far_from_crash_is_ignored(make_request, bases):
    leg = scene_eta.estimate_scene_leg(make_request(latitude=28.59, longitude=77.16))
    assert leg.source == "ASSUMED"


def test_state_reports_both_legs(client):
    s = client.post("/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER").json()
    assert s["scene_eta_minutes"] == 10
    assert s["scene_eta_source"] == "ASSUMED"
    assert s["hospital_arrival_minutes"] == 10 + s["selected_hospital"]["eta_minutes"]
    assert s["live_scene_eta_seconds"] == pytest.approx(600, abs=3)
    assert s["live_eta_seconds"] == pytest.approx(s["hospital_arrival_minutes"] * 60, abs=3)
    assert s["projected_door_to_ct_mins"] == s["hospital_arrival_minutes"] + 6
    assert "arrival (ETA 24 min)" in s["er_prep_checklist"][0]["action"]


def test_no_hospital_still_has_a_scene_leg(client):
    s = client.post("/api/crash/trigger", json=DELHI).json()
    assert s["live_scene_eta_seconds"] == pytest.approx(600, abs=3)
    assert s["hospital_arrival_minutes"] is None
    assert s["live_eta_seconds"] is None


def test_countdowns_tick_from_the_trigger(client):
    client.post("/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER")
    st = main.current_state.model_copy(update={"created_at_epoch": time.time() - 660})
    assert main._live_eta_seconds(st, st.scene_eta_minutes) == 0
    assert main._live_eta_seconds(st, st.hospital_arrival_minutes) == pytest.approx(24 * 60 - 660, abs=2)
