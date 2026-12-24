"""C: each hospital says what would change the result, computed by re-running the router."""

from app.engines.tpl_router import route_to_tpl_hospital


def _explain(d):
    return {h.hospital_id: h.what_would_change for h in d.hospital_candidates}


def test_direct_case(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(make_request(), make_vitals(), [
        make_hospital("CLINIC", 6, capable=False),
        make_hospital("APEX", 14),
        make_hospital("TPL2", 21, tpl_level="TPL-2 (District Trauma)", has_neurosurgery=False),
        make_hospital("FAR", 60),
    ])
    e = _explain(d)
    assert "Hospital TPL2 would be chosen" in e["APEX"]
    assert "CT" in e["CLINIC"] and "ICU" in e["CLINIC"]
    assert "more points" in e["TPL2"] and "Hospital APEX" in e["TPL2"]
    assert "54 min" in e["FAR"] and "20 min" in e["FAR"]


def test_losing_the_only_capable_hospital_means_call_108(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(), [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 14)]
    )
    assert "108" in _explain(d)["APEX"]


def test_airway_case_names_the_alternative(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(airway_cardiac_emergency=True, airway_evidence=["no pulse"]),
        [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 14)],
    )
    assert "Hospital APEX would be chosen" in _explain(d)["CLINIC"]


def test_every_hospital_is_explained_on_presets(make_request, make_vitals):
    for tier in ("CRITICAL", "MODERATE"):
        d = route_to_tpl_hospital(make_request(), make_vitals(tier))
        assert all(h.what_would_change for h in d.hospital_candidates)


def test_airway_case_admits_when_nothing_would_change(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(airway_cardiac_emergency=True, airway_evidence=["no pulse"]),
        [make_hospital("APEX", 5), make_hospital("CLINIC", 9, capable=False)],
    )
    assert _explain(d)["APEX"] == "Nothing: it is also the best choice without the airway or cardiac emergency."
