"""Realistic hospital set: data labels, required case types, and honest strategy comparison."""

import json
import re
from pathlib import Path

import pytest

from app.engines.tpl_router import TPL1_BONUS_MIN
from app.engines.voice_triage import extract_paramedic_vitals

BENCH = Path(__file__).resolve().parents[1] / "benchmarks"


@pytest.fixture(scope="module")
def data():
    return json.loads((BENCH / "hospitals_realistic.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def result():
    from benchmarks.realistic_eval import run_realistic

    return run_realistic()


def test_hospitals_are_real_places_with_unverified_capabilities(data):
    assert set(data["corridors"]) == {"NH-48_CHENNAI", "NH-16_ODISHA"}
    for corridor in data["corridors"].values():
        hospitals = corridor["hospitals"]
        assert 8 <= len(hospitals) <= 10
        for h in hospitals:
            assert h["capability_status"] == "illustrative, unverified"
            assert re.fullmatch(r"(node|way|relation)/\d+", h["osm"])
        for scene in corridor["scenes"]:
            assert set(scene["drive"]) == {h["hospital_id"] for h in hospitals}


def test_required_case_types_are_present(result):
    coverage = result["summary"]["case_coverage"]
    assert coverage["nearest_capable_lacks_a_needed_service"] > 0
    assert coverage["nearest_match_is_tpl2_with_a_farther_tpl1"] > 0
    assert coverage["nearest_hospital_is_capable"] > 0


def test_patient_needs_and_tiers_are_as_labelled():
    from benchmarks.realistic_eval import PATIENTS, make_request

    assert {(p.needs_neuro, p.needs_blood) for p in PATIENTS} == {(True, False), (False, True), (True, True), (False, False)}
    tiers = {p.key: extract_paramedic_vitals(make_request("NH-48_CHENNAI", 12.96, 79.94, p)).iss_risk_tier
             for p in PATIENTS}
    assert tiers == {"TBI": "CRITICAL", "HEMORRHAGE": "CRITICAL", "TBI+HEMORRHAGE": "CRITICAL", "CHEST": "HIGH"}


def test_farther_tpl1_wins_only_within_the_tier_bonus(result):
    t = result["summary"]["farther_tpl1"]
    assert t["chosen"] > 0 and t["not_chosen"] > 0
    assert t["largest_extra_min_when_chosen"] <= TPL1_BONUS_MIN <= t["smallest_extra_min_when_not_chosen"]


def test_reports_when_the_router_ignores_the_patient(result):
    s, by_scene = result["summary"], {}
    for c in result["cases"]:
        by_scene.setdefault(c["scene_id"], set()).add(c["picks"]["router"]["hospital_id"])
    assert s["scenes_with_one_router_pick_for_all_patients"] == sum(len(v) == 1 for v in by_scene.values())


def test_eval_and_docs_publish_the_comparison(result):
    from benchmarks.run_eval import run_evaluation

    results = run_evaluation()
    assert results["summary"]["realistic_routing"] == result["summary"]
    assert results["realistic_routing_cases"] == result["cases"]
    root = BENCH.parents[1]
    for doc in ("README.md", "docs/FAILURE_MODES.md"):
        text = (root / doc).read_text(encoding="utf-8")
        block = text[text.index("<!-- metrics:start"):text.index("<!-- metrics:end")]
        assert "illustrative, unverified" in block
        for r in result["summary"]["strategies"].values():
            assert f"{r['match_rate_pct']:.1f}%" in block and f"{r['mean_drive_min']:.1f} min" in block
        for scene in {i.split("/")[0] for ids in result["summary"]["router_differs_from"]["nearest_with_what_patient_needs"].values()
                      if isinstance(ids, list) for i in ids}:
            assert scene in block


def test_all_strategies_report_match_and_drive_time(result):
    s = result["summary"]
    assert set(s["strategies"]) == {
        "router", "nearest", "second_in_file_order", "nearest_with_ct_and_icu",
        "nearest_with_what_patient_needs", "random_capable"
    }
    for r in s["strategies"].values():
        assert 0 <= r["match_rate_pct"] <= 100 and r["mean_drive_min"] > 0


def test_totals_agree_with_the_published_cases(result):
    cases, s = result["cases"], result["summary"]
    assert len(cases) == s["cases"] == 64
    for name in cases[0]["picks"]:
        picks = [c["picks"][name] for c in cases]
        assert s["strategies"][name]["matched"] == sum(p["match"] for p in picks)
        assert s["strategies"][name]["mean_drive_min"] == pytest.approx(sum(p["drive_min"] for p in picks) / 64, abs=0.06)
    for name, d in s["router_differs_from"].items():
        ids = [c["case_id"] for c in cases if c["picks"]["router"]["hospital_id"] != c["picks"][name]["hospital_id"]]
        parts = [d["match_gained"], d["match_lost"], d["same_match_longer_drive"], d["same_match_not_longer"]]
        assert sorted(sum(parts, [])) == sorted(ids)


def test_best_simple_rule_is_published_and_never_beaten(result):
    s = result["summary"]["strategies"]
    best = s["nearest_with_what_patient_needs"]
    assert best["matched"] == result["summary"]["cases"] >= s["router"]["matched"]
    direct = [c["picks"] for c in result["cases"] if c["router_recommendation"] == "DIRECT_TO_TRAUMA_CENTRE"]
    like = result["summary"]["direct_cases"]
    assert like["cases"] == len(direct)
    for name in ("router", "nearest_with_what_patient_needs"):
        assert like[name] == pytest.approx(sum(p[name]["drive_min"] for p in direct) / len(direct), abs=0.06)
    text = (BENCH.parents[1] / "README.md").read_text(encoding="utf-8")
    assert "not more accurate than" in text and "explained decision" in text


def test_result_is_repeatable(result):
    from benchmarks.realistic_eval import run_realistic

    assert run_realistic() == result
