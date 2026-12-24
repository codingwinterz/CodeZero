"""D: bay lock is shared state, stale incidents are not restored, and the demo can be reset."""

from fastapi.testclient import TestClient

from app import main

PRESET = "/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER"


def test_bay_lock_is_stored_and_reaches_every_device(client):
    iid = client.post(PRESET).json()["incident_id"]
    with client.websocket_connect("/ws") as phone, client.websocket_connect("/ws") as dispatch:
        phone.receive_json(), dispatch.receive_json()
        r = client.post(f"/api/incidents/{iid}/bay-lock", json={"locked": True})
        assert r.status_code == 200 and r.json()["bay_locked_at_ist"]
        for ws in (phone, dispatch):
            msg = ws.receive_json()
            assert msg["incident_id"] == iid and msg["bay_locked_at_ist"]
    assert client.get(f"/api/incidents/{iid}").json()["bay_locked_at_ist"]
    assert client.get("/api/state").json()["bay_locked_at_ist"]


def test_bay_can_be_released(client):
    iid = client.post(PRESET).json()["incident_id"]
    client.post(f"/api/incidents/{iid}/bay-lock", json={"locked": True})
    assert client.post(f"/api/incidents/{iid}/bay-lock", json={"locked": False}).json()["bay_locked_at_ist"] is None


def test_stage_change_keeps_the_bay_lock(client):
    iid = client.post(PRESET).json()["incident_id"]
    client.post(f"/api/incidents/{iid}/bay-lock", json={"locked": True})
    r = client.patch(f"/api/incidents/{iid}/stage", json={"status_stage": "EDAR_SUBMITTED"})
    assert r.json()["bay_locked_at_ist"]


def test_cannot_lock_a_bay_without_a_hospital_or_incident(client):
    from tests.test_api import DELHI

    assert client.post("/api/incidents/NOPE/bay-lock", json={"locked": True}).status_code == 404
    iid = client.post("/api/crash/trigger", json=DELHI).json()["incident_id"]
    assert client.post(f"/api/incidents/{iid}/bay-lock", json={"locked": True}).status_code == 409


def test_restart_starts_clean(client):
    client.post(PRESET)
    with TestClient(main.app) as restarted:
        assert restarted.get("/api/state").json()["incident_active"] is False
        assert restarted.get("/api/incidents").json() == []


def test_reset_clears_every_screen_but_keeps_history_on_disk(client):
    iid = client.post(PRESET).json()["incident_id"]
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        assert client.post("/api/demo/reset").status_code == 200
        assert ws.receive_json()["incident_active"] is False
    assert client.get("/api/incidents").json() == []
    assert client.get(f"/api/incidents/{iid}").status_code == 200
