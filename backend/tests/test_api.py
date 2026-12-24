"""End-to-end API behaviour with live geo lookups stubbed out."""

DELHI = {
    "latitude": 28.59, "longitude": 77.16, "peak_g_force": 7.0, "vehicle_type": "Four-Wheeler-Car",
    "caller_transcript": "unconscious, severe bleeding", "scenario_id": "MAP_CLICK",
}


def test_no_capable_incident_is_stored_and_broadcast(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        body = client.post("/api/crash/trigger", json=DELHI).json()
        assert ws.receive_json()["incident_id"] == body["incident_id"]
    assert body["recommendation"] == "NO_CAPABLE_FACILITY"
    assert body["selected_hospital"] is None
    assert any("call 108" in a for a in body["system_alerts"])
    assert body["edar_police_report"]["receiving_trauma_centre"].startswith("Not assigned")
    queue = client.get("/api/incidents").json()
    assert queue[0]["incident_id"] == body["incident_id"]
    assert queue[0]["selected_hospital_name"] == "Not assigned"
