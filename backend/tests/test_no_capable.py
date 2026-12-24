"""A3: no verified trauma-capable facility means "call 108", never a low-scored winner."""

import asyncio

from app.engines import geo_live
from app.engines.tpl_router import route_to_tpl_hospital


def _unverified(make_hospital, hid, eta):
    return make_hospital(
        hid, eta, tpl_level="Unverified", capability_source="UNVERIFIED",
        has_ct_scan=None, has_blood_bank=None, has_neurosurgery=None, icu_beds_available=None,
    )


def _assert_no_capable(d):
    assert d.recommendation == "NO_CAPABLE_FACILITY"
    assert d.selected_hospital is None
    assert not any(h.selected for h in d.hospital_candidates)
    assert "No verified trauma-capable facility found, call 108" in d.decision_reasons[0].message
    assert d.er_prep_checklist == []
    assert d.projected_door_to_ct_mins is None


def test_only_clinics(make_request, make_vitals, make_hospital):
    _assert_no_capable(route_to_tpl_hospital(make_request(), make_vitals(), [make_hospital("C", 4, capable=False)]))


def test_no_candidates_at_all(make_request, make_vitals):
    _assert_no_capable(route_to_tpl_hospital(make_request(), make_vitals(), []))


def test_unverified_hospitals_never_win(make_request, make_vitals, make_hospital):
    for tier in ("CRITICAL", "MODERATE"):
        d = route_to_tpl_hospital(make_request(), make_vitals(tier), [_unverified(make_hospital, "OSM", 5)])
        _assert_no_capable(d)
        assert d.hospital_candidates[0].status == "UNVERIFIED"
        assert "CAPABILITY_UNVERIFIED" in {r.code for r in d.hospital_candidates[0].reasons}


def test_airway_emergency_still_goes_to_nearest_unverified_and_says_call_108(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(airway_cardiac_emergency=True, airway_evidence=["no pulse"]),
        [_unverified(make_hospital, "OSM", 5)],
    )
    assert d.recommendation == "STABILISE_FIRST"
    assert d.selected_hospital.hospital_id == "OSM"
    assert "NO_CAPABLE_FACILITY" in {r.code for r in d.decision_reasons}


def test_live_discovery_never_invents_capabilities():
    h = geo_live.unverified_hospital("OSM-1", "Rajiv Gandhi Government General Hospital", "NH-48_CHENNAI", 13.08, 80.27, 13.0, 80.2)
    assert (h.has_ct_scan, h.has_blood_bank, h.has_neurosurgery, h.icu_beds_available) == (None,) * 4
    assert h.tpl_level == "Unverified"


def test_name_filter_uses_whole_words():
    ok = geo_live.is_plausible_emergency_facility
    assert ok("Rajiv Gandhi Government General Hospital")
    assert not ok("Sri ENT Hospital")
    assert not ok("Vasan Eye Care Hospital")
    assert not ok("Goyal MRI & Diagnostic Centre")


def _offline_geo(monkeypatch, request):
    async def none(*a, **k):
        return None

    async def empty(*a, **k):
        return []

    monkeypatch.setattr(geo_live, "_discover_overpass_hospitals", empty)
    monkeypatch.setattr(geo_live, "_fetch_nominatim_road", none)
    monkeypatch.setattr(geo_live, "_fetch_osrm_route", none)
    from app.engines.tpl_router import load_corridor_hospitals

    return asyncio.run(
        geo_live.resolve_live_geo_and_routes(request, load_corridor_hospitals(request.corridor_id), True)
    )


def test_far_away_crash_is_not_sent_to_a_preset_hospital(make_request, make_vitals, monkeypatch):
    for scenario in ("MAP_CLICK", "CUSTOM_SIMULATOR"):
        req = make_request(latitude=28.59, longitude=77.16, scenario_id=scenario)
        geo = _offline_geo(monkeypatch, req)
        assert geo.updated_candidates == []
        _assert_no_capable(route_to_tpl_hospital(req, make_vitals(), geo.updated_candidates))


def test_crash_near_corridor_keeps_preset_hospitals(make_request, make_vitals, monkeypatch):
    req = make_request(latitude=12.99, longitude=79.97, scenario_id="MAP_CLICK")
    geo = _offline_geo(monkeypatch, req)
    d = route_to_tpl_hospital(req, make_vitals(), geo.updated_candidates)
    assert d.selected_hospital.hospital_id == "NH48-HOSP-02"
