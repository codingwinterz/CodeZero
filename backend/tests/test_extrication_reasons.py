"""A4: VEERA trigger. A5: every decision carries machine-readable reasons."""

import pytest

from app.engines.tpl_router import route_to_tpl_hospital
from app.engines.voice_triage import extract_paramedic_vitals


def _route(request):
    return route_to_tpl_hospital(request, extract_paramedic_vitals(request))


@pytest.mark.parametrize("vehicle", ["Two-Wheeler", "Four-Wheeler-Car", "Auto-Rickshaw", "Bus"])
def test_g_force_alone_never_triggers_extrication(make_request, vehicle):
    d = _route(make_request(vehicle_type=vehicle, peak_g_force=10.5))
    assert d.extrication_unit_dispatched is False


def test_heavy_truck_triggers_extrication(make_request):
    d = _route(make_request(vehicle_type="Heavy-Truck-Collision", peak_g_force=5.0))
    assert d.extrication_unit_dispatched is True
    assert "EXTRICATION_HEAVY_TRUCK" in {r.code for r in d.decision_reasons}


def test_reported_entrapment_triggers_extrication_for_any_vehicle(make_request):
    d = _route(make_request(caller_transcript="driver is trapped inside the car", peak_g_force=4.0))
    assert d.extrication_unit_dispatched is True
    assert "EXTRICATION_ENTRAPMENT_REPORTED" in {r.code for r in d.decision_reasons}


def test_negated_entrapment_does_not_trigger(make_request):
    d = _route(make_request(caller_transcript="driver is not trapped", peak_g_force=9.0))
    assert d.extrication_unit_dispatched is False


def test_every_hospital_and_decision_has_reasons(make_request):
    for corridor in ("NH-48_CHENNAI", "NH-16_ODISHA"):
        for text in ("unconscious, severe bleeding", "minor cut, talking", "not breathing"):
            d = _route(make_request(corridor_id=corridor, caller_transcript=text))
            assert d.decision_reasons
            for h in d.hospital_candidates:
                assert h.reasons, f"{h.name} has no reasons"
                assert all(r.code == r.code.upper() and r.message for r in h.reasons)


def test_score_components_add_up_to_the_score(make_request):
    d = _route(make_request(caller_transcript="unconscious, severe bleeding"))
    for h in d.hospital_candidates:
        assert h.routing_score == pytest.approx(min(100, max(0, sum(h.score_components.values()))), abs=0.11)
