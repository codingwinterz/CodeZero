"""A1: capability bypass rule and the maximum extra time it is allowed to cost."""


from app.engines.tpl_router import route_to_tpl_hospital


def _codes(reasons):
    return {r.code for r in reasons}


def test_critical_bypasses_near_clinic_for_capable_hospital(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(), [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 14)]
    )
    assert d.selected_hospital.hospital_id == "APEX"
    assert d.recommendation == "DIRECT_TO_TRAUMA_CENTRE"


def test_capable_hospital_beyond_limit_means_stabilise_at_nearest(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(), [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 27)]
    )
    assert d.recommendation == "STABILISE_THEN_TRANSFER"
    assert d.selected_hospital.hospital_id == "CLINIC"
    assert d.transfer_target.hospital_id == "APEX"
    assert "MAX_BYPASS_EXCEEDED" in _codes(d.decision_reasons)


def test_exactly_at_limit_is_still_direct(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(), [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 26)]
    )
    assert d.recommendation == "DIRECT_TO_TRAUMA_CENTRE"


def test_limit_is_applied_before_scoring(make_request, make_vitals, make_hospital):
    """A far apex centre must not hide a capable district hospital that is within the limit."""
    near_tpl2 = make_hospital("TPL2", 5, tpl_level="TPL-2 (District Trauma)", has_neurosurgery=False)
    d = route_to_tpl_hospital(make_request(), make_vitals(consciousness_gcs=14), [near_tpl2, make_hospital("FAR_APEX", 120)])
    assert d.recommendation == "DIRECT_TO_TRAUMA_CENTRE"
    assert d.selected_hospital.hospital_id == "TPL2"


def test_limit_is_configurable(make_request, make_vitals, make_hospital, monkeypatch):
    monkeypatch.setenv("CODEZERO_MAX_BYPASS_MIN", "5")
    d = route_to_tpl_hospital(
        make_request(), make_vitals(), [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 14)]
    )
    assert d.recommendation == "STABILISE_THEN_TRANSFER"
    assert d.max_bypass_minutes == 5
    assert "5" in next(r for r in d.decision_reasons if r.code == "MAX_BYPASS_EXCEEDED").message


def test_clinic_checklist_does_not_ask_for_a_ct_it_does_not_have(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(), [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 60)]
    )
    text = " ".join(i.action for i in d.er_prep_checklist)
    assert "CT gantry" not in text
    assert "Hospital APEX" in text
    assert d.projected_door_to_ct_mins is None


def test_presets_still_go_direct(make_request, make_vitals):
    for corridor, expected in (("NH-48_CHENNAI", "NH48-HOSP-02"), ("NH-16_ODISHA", "NH16-HOSP-02")):
        d = route_to_tpl_hospital(make_request(corridor_id=corridor), make_vitals())
        assert d.selected_hospital.hospital_id == expected
