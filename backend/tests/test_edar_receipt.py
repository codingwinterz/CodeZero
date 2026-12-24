"""F: eDAR severity and jurisdiction, and the Good Samaritan receipt hash."""

import hashlib

import pytest

from app.engines.edar_compiler import compile_edar_police_report
from app.engines.legal_shield import generate_good_samaritan_pass


def _edar(request, vitals, hospital=None):
    receipt = generate_good_samaritan_pass(request, "CZ-TEST")
    return compile_edar_police_report(request, receipt, vitals, hospital, False)


@pytest.mark.parametrize("tier, label", [("CRITICAL", "Grievous, life-threatening"), ("HIGH", "Grievous"),
                                         ("MODERATE", "Minor, needs hospital care"), ("LOW", "Minor")])
def test_severity_follows_the_triage_tier(make_request, make_vitals, tier, label):
    text = _edar(make_request(), make_vitals(tier)).injury_severity_classification
    assert text.split(" (")[0] == label
    assert "provisional" in text.lower() and tier in text


def test_corridor_details_only_apply_near_the_corridor(make_request, make_vitals):
    near = _edar(make_request(), make_vitals())
    assert near.state_code == "TN" and near.sanjaya_blackspot_flag is True
    far = _edar(make_request(latitude=28.59, longitude=77.16), make_vitals())
    assert far.sanjaya_blackspot_flag is False
    assert "Sriperumbudur" not in far.model_dump_json() and "SANJAYA-TN" not in far.model_dump_json()
    assert far.populated_field_count == sum(1 for f in FAR_KNOWN if getattr(far, f) != "Not determined")


FAR_KNOWN = [
    "edar_case_id", "incident_timestamp_ist", "state_code", "police_station_jurisdiction", "corridor_highway_code",
    "highway_km_marker", "gps_latitude", "gps_longitude", "highway_geometry_context", "road_surface_and_weather",
    "vehicle_involvement_type", "collision_mechanism", "impact_telemetry_peak_g", "injury_severity_classification",
    "receiving_trauma_centre", "good_samaritan_certificate_ref", "sanjaya_blackspot_flag", "extrication_and_rescue_flag",
]


def test_nothing_claims_the_packet_was_sent_to_police_systems(client):
    iid = client.post("/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER").json()["incident_id"]
    r = client.patch(f"/api/incidents/{iid}/stage", json={"status_stage": "EDAR_SUBMITTED"}).json()
    assert r["edar_police_report"]["irad_sync_status"] == "APPROVED_LOCALLY_NOT_SENT"


def test_receipt_hash_can_be_recomputed_and_detects_changes(make_request):
    request = make_request(good_samaritan_name=" Test Person ")
    r = generate_good_samaritan_pass(request, "CZ-TEST")

    def digest(name="Test Person", lat=r.latitude):
        parts = [r.certificate_id, r.issued_at_ist, "CZ-TEST", r.corridor_id, f"{lat:.6f}", f"{r.longitude:.6f}", name,
                 "MVA-2019-SEC-134A"]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()

    assert r.verification_hash_sha256 == digest()
    assert r.verification_hash_sha256 != digest(name="Someone Else")
    assert r.verification_hash_sha256 != digest(lat=r.latitude + 0.001)


def test_receipts_are_unique(make_request):
    a, b = (generate_good_samaritan_pass(make_request(), "CZ-TEST") for _ in range(2))
    assert a.certificate_id != b.certificate_id and a.verification_hash_sha256 != b.verification_hash_sha256


def test_unknown_road_is_not_given_the_preset_landmark(make_request, make_vitals):
    report = _edar(make_request(latitude=12.99, longitude=80.0), make_vitals())
    assert report.highway_km_marker == "GPS 12.99000, 80.00000 (road name unknown)"
