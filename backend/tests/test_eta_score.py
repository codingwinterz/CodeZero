"""B4: drive time is a real part of the score, and the eval reports simple baselines beside the router."""

import re
from pathlib import Path

import pytest

from app.engines.tpl_router import route_to_tpl_hospital

ROOT = Path(__file__).resolve().parents[2]


def _score(make_request, make_vitals, hospital):
    return route_to_tpl_hospital(make_request(), make_vitals(), [hospital]).hospital_candidates[0]


def test_every_extra_minute_lowers_the_score(make_request, make_vitals, make_hospital):
    scores = [_score(make_request, make_vitals, make_hospital("H", eta)).routing_score for eta in (5, 10, 15, 20, 25, 35)]
    assert scores == sorted(scores, reverse=True) and len(set(scores)) == len(scores)


def test_one_point_is_one_minute(make_request, make_vitals, make_hospital):
    h = _score(make_request, make_vitals, make_hospital("H", 20))
    assert h.score_components == {"eta": 80.0, "tier": 3.0}


@pytest.mark.parametrize("gcs, expected", [(13, "DISTRICT"), (12, "APEX"), (8, "APEX")])
def test_farther_apex_wins_only_if_neurosurgery_may_be_needed(make_request, make_vitals, make_hospital, gcs, expected):
    district = make_hospital("DISTRICT", 18, tpl_level="TPL-2 (District Trauma)", has_neurosurgery=False)
    vitals = make_vitals(consciousness_gcs=gcs)
    d = route_to_tpl_hospital(make_request(), vitals, [district, make_hospital("APEX", 37)])
    assert d.selected_hospital.hospital_id == expected


def test_eval_reports_baselines_next_to_the_router():
    from benchmarks.run_eval import run_evaluation

    summary = run_evaluation()["summary"]
    assert "secondary_transfer_avoidance" not in summary
    rc = summary["rule_conformance"]
    assert "not clinical evidence" in rc["note"] and "circular" in rc["note"]
    s = rc["strategies"]
    assert set(s) == {"router", "nearest", "second_in_file_order", "nearest_with_ct_and_icu"}
    assert s["router"]["conforming"] == rc["conforming"]
    assert s["nearest"]["conforming"] == 0
    assert s["nearest_with_ct_and_icu"]["conforming"] == rc["critical_incidents"]


@pytest.mark.parametrize("path", ["README.md", "docs/FAILURE_MODES.md", "docs/ASSUMPTIONS.md",
                                  "submission_assets/outro_card.html", "submission_assets/generate_docs.py",
                                  "submission_assets/record_demo.py", "submission_assets/intro_3d.html",
                                  "frontend/src/components/SecondaryViews.tsx"])
def test_latency_is_never_typed_by_hand(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    text = re.sub(r"<!-- metrics:start.*?metrics:end -->", "", text, flags=re.S)
    assert re.findall(r"\b\d+(?:\.\d+)? ?ms\b", text) == []
