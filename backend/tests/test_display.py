"""Display-only rules: what the screens show for a decision, the map and the timing figures."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app.engines.tpl_router import route_to_tpl_hospital

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
HEAD_INJURY = ["Severe Head Injury / Intracranial Hemorrhage Risk"]


def _src(path: str) -> str:
    return (FRONTEND / "src" / path).read_text(encoding="utf-8")


def _panel(decision) -> dict[str, str]:
    """Render the real panel for this decision. Returns the HTML of each hospital's row by name."""
    if not (FRONTEND / "node_modules").is_dir() or not shutil.which("node"):
        pytest.skip("needs Node and an installed frontend")
    state = {
        "incident_active": True,
        "hospital_candidates": [h.model_dump(mode="json") for h in decision.hospital_candidates],
        "decision_reasons": [r.model_dump(mode="json") for r in decision.decision_reasons],
    }
    out = subprocess.run(["node", "scripts/render-panel.mjs"], cwd=FRONTEND, input=json.dumps(state),
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    rows = out.stdout.split('<li class="border-b')[1:]
    assert len(rows) == len(state["hospital_candidates"])
    return {re.search(r"Hospital \w+", row).group(): row for row in rows}


def test_partial_match_shows_words_instead_of_a_score(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(), make_vitals(suspected_injuries=HEAD_INJURY),
        [make_hospital("CLINIC", 4, capable=False), make_hospital("PARTIAL", 12, has_neurosurgery=False)],
    )
    assert any(r.code == "PARTIAL_MATCH_WITHIN_LIMIT" for r in d.decision_reasons)
    rows = _panel(d)
    assert "Partial match" in rows["Hospital PARTIAL"] and ">Score<" not in rows["Hospital PARTIAL"]
    assert ">Score<" in rows["Hospital CLINIC"] and "Partial match" not in rows["Hospital CLINIC"]


def test_full_match_still_shows_its_score(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(make_request(), make_vitals(suspected_injuries=HEAD_INJURY), [make_hospital("FULL", 12)])
    row = _panel(d)["Hospital FULL"]
    assert ">Score<" in row and f">{d.selected_hospital.routing_score:.0f}<" in row and "Partial match" not in row


def test_map_tiles_do_not_depend_on_the_preset_data_switch():
    assert "demo_offline" not in _src("components/CorridorMap.tsx")


def test_offline_outline_uses_the_highway_points_in_the_repo():
    data = json.loads((ROOT / "backend/benchmarks/hospitals_realistic.json").read_text(encoding="utf-8"))
    generated = _src("generated/corridors.ts")
    outline = json.loads(generated[generated.index("= [") + 2:].rstrip().rstrip(";"))
    assert [c["road"] for c in outline] == ["NH-48", "NH-16"]
    for drawn, source in zip(outline, data["corridors"].values()):
        assert drawn["points"] == [[s["latitude"], s["longitude"]] for s in source["scenes"]]
        known = [[h["latitude"], h["longitude"]] for h in source["hospitals"]]
        assert drawn["places"] and all(p["at"] in known for p in drawn["places"])


def test_timing_figures_come_from_the_last_run_and_say_what_they_measure():
    views, header = _src("components/SecondaryViews.tsx"), _src("components/CommandHeader.tsx")
    assert "Last benchmark run: {" in views and "this machine" in views
    assert "data.meta.generated_at_ist" in views
    assert ">Rules<" not in header and "Rule time, this case" in header and "Request time" in header
