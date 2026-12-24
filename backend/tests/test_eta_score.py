"""B4: drive time is a real part of the score, and the eval reports simple baselines beside the router."""

import json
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


def test_penalty_grows_past_the_max_bypass_time(make_request, make_vitals, make_hospital):
    at = {eta: _score(make_request, make_vitals, make_hospital("H", eta)) for eta in (20, 30, 40, 120)}
    assert at[20].score_components["late"] == 0
    assert at[30].score_components["late"] == -20 and at[40].score_components["late"] == -40
    assert at[120].routing_score < 10
    assert any(r.code == "LATE_ARRIVAL" for r in at[30].reasons)


def test_penalty_starts_at_the_configured_limit(make_request, make_vitals, make_hospital, monkeypatch):
    monkeypatch.setenv("CODEZERO_MAX_BYPASS_MIN", "30")
    assert _score(make_request, make_vitals, make_hospital("H", 30)).score_components["late"] == 0


@pytest.mark.parametrize("gcs, expected", [(12, "DISTRICT"), (8, "APEX")])
def test_late_apex_wins_only_if_neurosurgery_may_be_needed(make_request, make_vitals, make_hospital, gcs, expected):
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


def test_published_latency_matches_the_eval_file():
    lat = json.loads((ROOT / "backend/benchmarks/eval_results.json").read_text(encoding="utf-8"))["summary"]["latency_end_to_end"]
    for path in ("README.md", "docs/FAILURE_MODES.md"):
        assert f"{lat['mean_ms']:.2f} ms mean, {lat['p95_ms']:.2f} ms p95" in (ROOT / path).read_text(encoding="utf-8")
