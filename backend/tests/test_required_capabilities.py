"""Patient needs come first: hospitals missing a needed service are ruled out, then drive time decides."""

import pytest

from app.engines import tpl_router
from app.engines.tpl_router import route_to_tpl_hospital

TPL2 = "TPL-2 (District Trauma)"
CHEST = {"consciousness_gcs": 14, "suspected_injuries": ["Suspected Thoracic Crush Injury"], "bleeding_severity": "NONE"}
HEAD = {"suspected_injuries": ["Severe Head Bleed / Suspected Traumatic Brain Injury (TBI)"], "bleeding_severity": "NONE"}


@pytest.mark.parametrize("overrides, extra", [
    (CHEST, set()),
    ({**CHEST, "consciousness_gcs": 13}, set()),
    ({**CHEST, "consciousness_gcs": 12}, {"neurosurgery"}),
    ({**HEAD, "consciousness_gcs": 15}, {"neurosurgery"}),
    ({**CHEST, "bleeding_severity": "SEVERE"}, {"blood_bank"}),
    ({**CHEST, "bleeding_severity": "CRITICAL_SUSPECTED"}, {"blood_bank"}),
    ({**CHEST, "suspected_injuries": ["Suspected Internal Hemorrhage"]}, {"blood_bank"}),
    ({**HEAD, "consciousness_gcs": 7, "bleeding_severity": "SEVERE"}, {"neurosurgery", "blood_bank"}),
])
@pytest.mark.parametrize("tier", ["CRITICAL", "HIGH"])
def test_needs_come_from_the_patient(make_vitals, tier, overrides, extra):
    assert set(tpl_router.required_capabilities(make_vitals(tier, **overrides))) == {"ct", "icu"} | extra


def test_low_blood_pressure_alone_needs_a_blood_bank(make_request):
    from app.engines.voice_triage import extract_paramedic_vitals

    v = extract_paramedic_vitals(make_request(paramedic_transcript="Male ~40, GCS 15, BP 80/50"))
    assert "blood_bank" in tpl_router.required_capabilities(v)


def test_head_injury_passes_a_nearer_hospital_without_neurosurgery(make_request, make_vitals, make_hospital):
    near = make_hospital("NEAR", 5, tpl_level=TPL2, has_neurosurgery=False)
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [near, make_hospital("NEURO", 24, tpl_level=TPL2)])
    assert d.selected_hospital.hospital_id == "NEURO"
    rejected = next(h for h in d.hospital_candidates if h.hospital_id == "NEAR")
    assert rejected.status == "REJECTED"
    assert {r.code: r.effect for r in rejected.reasons}["NO_NEUROSURGERY"] == "REJECT"


def test_bleeding_passes_a_nearer_hospital_without_blood(make_request, make_vitals, make_hospital):
    near = make_hospital("NEAR", 5, has_blood_bank=False)
    vitals = make_vitals(**{**CHEST, "bleeding_severity": "SEVERE"})
    d = route_to_tpl_hospital(make_request(), vitals, [near, make_hospital("BLOOD", 12, tpl_level=TPL2)])
    assert d.selected_hospital.hospital_id == "BLOOD"


@pytest.mark.parametrize("tpl2_eta, tpl1_eta, expected", [(5, 25, "TPL2"), (12, 16, "TPL2"), (12, 14, "TPL1")])
def test_tier_only_breaks_near_ties(make_request, make_vitals, make_hospital, tpl2_eta, tpl1_eta, expected):
    d = route_to_tpl_hospital(make_request(), make_vitals(**CHEST), [
        make_hospital("TPL1", tpl1_eta), make_hospital("TPL2", tpl2_eta, tpl_level=TPL2),
    ])
    assert d.selected_hospital.hospital_id == expected


def test_needed_service_beyond_the_limit_means_stabilise_then_transfer(make_request, make_vitals, make_hospital):
    near = make_hospital("NEAR", 5, tpl_level=TPL2, has_neurosurgery=False)
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [near, make_hospital("NEURO", 60)])
    assert d.recommendation == "STABILISE_THEN_TRANSFER"
    assert (d.selected_hospital.hospital_id, d.transfer_target.hospital_id) == ("NEAR", "NEURO")
    assert any("Hospital NEURO" in item.action for item in d.er_prep_checklist)


def test_head_injury_with_no_neurosurgery_in_range_goes_to_nearest_ct_and_icu(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [
        make_hospital("CLINIC", 3, capable=False),
        make_hospital("NEAR", 9, tpl_level=TPL2, has_neurosurgery=False),
        make_hospital("FARTHER", 11, has_neurosurgery=False),
        make_hospital("NEURO", 60),
    ])
    assert d.recommendation == "STABILISE_THEN_TRANSFER"
    assert (d.selected_hospital.hospital_id, d.transfer_target.hospital_id) == ("NEAR", "NEURO")
    first = d.decision_reasons[0]  # the console and ER board banners print this one
    assert first.code == "PARTIAL_MATCH_WITHIN_LIMIT"
    for words in ("Missing: neurosurgery", "secondary transfer", "receiving ER and 108"):
        assert words in first.message
    order = [h.hospital_id for h in d.hospital_candidates]
    assert order.index("FARTHER") < order.index("CLINIC")
    text = {h.hospital_id: h.what_would_change for h in d.hospital_candidates}
    assert "57 min" in text["NEAR"] and "Hospital NEURO" in text["NEAR"]


def test_partial_match_still_prepares_ct_and_plans_the_transfer(make_request, make_vitals, make_hospital):
    near = make_hospital("NEAR", 9, tpl_level=TPL2, has_neurosurgery=False)
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [near, make_hospital("NEURO", 60)])
    actions = " ".join(i.action for i in d.er_prep_checklist)
    assert "CT scanner" in actions and "Hospital NEURO" in actions and "108" in actions
    assert d.projected_door_to_ct_mins == 15


def test_partial_match_when_the_service_is_nowhere(make_request, make_vitals, make_hospital):
    near = make_hospital("NEAR", 5, tpl_level=TPL2, has_neurosurgery=False)
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [make_hospital("CLINIC", 3, capable=False), near])
    assert d.selected_hospital.hospital_id == "NEAR" and d.transfer_target is None
    assert "NO_CAPABLE_FACILITY" not in {r.code for r in d.decision_reasons}
    assert d.selected_hospital.what_would_change == "If it had neurosurgery, no transfer would be expected."


def test_partial_match_without_a_blood_bank_does_not_promise_blood(make_request, make_vitals, make_hospital):
    vitals = make_vitals(**{**CHEST, "bleeding_severity": "SEVERE"})
    d = route_to_tpl_hospital(make_request(), vitals, [make_hospital("NEAR", 5, has_blood_bank=False)])
    assert "Missing: a blood bank" in d.decision_reasons[0].message
    blood = next(i for i in d.er_prep_checklist if i.item_id == "ER-CHK-02")
    assert "No blood bank" in blood.action and "O-Negative" not in blood.action


def test_full_match_within_the_limit_beats_a_nearer_partial_match(make_request, make_vitals, make_hospital):
    near = make_hospital("NEAR", 5, has_neurosurgery=False)
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [near, make_hospital("NEURO", 25, tpl_level=TPL2)])
    assert d.selected_hospital.hospital_id == "NEURO"
    assert d.decision_reasons[0].code == "BEST_CAPABLE_WITHIN_LIMIT"


def test_partial_match_beyond_the_limit_is_not_used(make_request, make_vitals, make_hospital):
    clinic = make_hospital("CLINIC", 3, capable=False)
    far = make_hospital("FAR", 40, has_neurosurgery=False)
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [clinic, far, make_hospital("NEURO", 60)])
    assert d.decision_reasons[0].code == "MAX_BYPASS_EXCEEDED"
    assert (d.selected_hospital.hospital_id, d.transfer_target.hospital_id) == ("CLINIC", "NEURO")
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [clinic, far])
    assert d.recommendation == "NO_CAPABLE_FACILITY" and d.selected_hospital is None


def test_tangi_cases_still_stabilise_at_the_clinic_first():
    from benchmarks.realistic_eval import run_realistic

    result = run_realistic()
    tangi = [c for c in result["cases"] if c["scene_id"] == "NH16-S1"]
    assert len(tangi) == 4
    for c in tangi:
        assert c["router_rung"] == "MAX_BYPASS_EXCEEDED"
        assert c["picks"]["router"]["name"] == "Community Health Centre, Tangi"
    rungs = result["summary"]["router_rungs"]
    assert set(rungs) == {"BEST_CAPABLE_WITHIN_LIMIT", "PARTIAL_MATCH_WITHIN_LIMIT", "MAX_BYPASS_EXCEEDED", "NO_CAPABLE_FACILITY"}
    assert sum(rungs.values()) == result["summary"]["cases"]


def test_reasons_and_what_would_change_follow_the_rules(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(make_request(), make_vitals(**HEAD), [
        make_hospital("NEAR", 5, tpl_level=TPL2, has_neurosurgery=False),
        make_hospital("NEURO", 12, tpl_level=TPL2),
        make_hospital("FARTHER", 20, tpl_level=TPL2),
    ])
    needs = next(r for r in d.decision_reasons if r.code == "REQUIRED_CAPABILITIES")
    assert "CT" in needs.message and "neurosurgery" in needs.message and "blood" not in needs.message
    text = {h.hospital_id: h.what_would_change for h in d.hospital_candidates}
    assert text["NEAR"] == "It would be chosen if it had neurosurgery."
    assert "8 min" in text["FARTHER"] and "Hospital NEURO" in text["FARTHER"]
    all_text = " ".join([*text.values(), *(r.message for h in d.hospital_candidates for r in h.reasons)])
    assert "points" not in all_text


def test_realistic_head_injuries_reach_neurosurgery_when_it_is_within_the_limit():
    from benchmarks.realistic_eval import DATA_PATH, run_realistic
    import json

    corridors = json.loads(DATA_PATH.read_text(encoding="utf-8"))["corridors"].values()
    scenes = {s["scene_id"]: (s, c["hospitals"]) for c in corridors for s in c["scenes"]}
    checked = 0
    for case in run_realistic()["cases"]:
        if "TBI" not in case["patient"]:
            continue
        scene, hospitals = scenes[case["scene_id"]]
        eta = {k: v[0] for k, v in scene["drive"].items()}
        neuro = {h["hospital_id"] for h in hospitals
                 if h["has_neurosurgery"] and h["has_ct_scan"] and h["icu_beds_available"] > 0}
        if any(eta[i] - min(eta.values()) <= 20 for i in neuro):
            checked += 1
            assert case["picks"]["router"]["hospital_id"] in neuro, case["case_id"]
    assert checked > 0


def test_chest_patient_near_khordha_goes_to_the_close_capable_hospital():
    from benchmarks.realistic_eval import run_realistic

    case = next(c for c in run_realistic()["cases"] if c["case_id"] == "NH16-S3/CHEST")
    assert case["picks"]["router"]["drive_min"] == 12.5
    assert case["picks"]["router"]["match"] is True
