"""
Compare the router with simple strategies on real hospital locations (hospitals_realistic.json).

Every scene is paired with every patient. A choice "matches" if the hospital is listed with CT, an open
ICU bed, and neurosurgery or a blood bank when that patient needs it. Needs are written here by hand and
are not read from the router. Hospital capabilities are illustrative and unverified, so this compares
strategies on made-up capabilities. It is not clinical evidence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.engines.tpl_router import route_to_tpl_hospital
from app.engines.voice_triage import extract_paramedic_vitals
from app.models.schemas import CrashTriggerRequest, HospitalCandidate

# The router's fallback ladder, in order. The last two are both rung 3.
RUNGS = ("BEST_CAPABLE_WITHIN_LIMIT", "PARTIAL_MATCH_WITHIN_LIMIT", "MAX_BYPASS_EXCEEDED", "NO_CAPABLE_FACILITY")

DATA_PATH = Path(__file__).resolve().parent / "hospitals_realistic.json"


@dataclass(frozen=True)
class Patient:
    key: str
    note: str
    needs_neuro: bool
    needs_blood: bool


PATIENTS = (
    Patient("TBI", "Male ~30, GCS 6, severe head injury, BP 132/84", True, False),
    Patient("HEMORRHAGE", "Female ~35, GCS 13, suspected pelvic fracture, severe bleeding, BP 78/46", False, True),
    Patient("TBI+HEMORRHAGE", "Male ~27, GCS 7, severe head injury, severe bleeding, BP 80/50", True, True),
    Patient("CHEST", "Male ~50, GCS 14, chest trauma, rib fracture, BP 104/68", False, False),
)


def make_request(corridor_id: str, latitude: float, longitude: float, patient: Patient) -> CrashTriggerRequest:
    return CrashTriggerRequest(
        corridor_id=corridor_id,
        latitude=latitude,
        longitude=longitude,
        peak_g_force=7.0,
        vehicle_type="Four-Wheeler-Car",
        paramedic_transcript=patient.note,
        speech_clarity_ratio=0.85,
    )


def _capable(h: HospitalCandidate) -> bool:
    return bool(h.has_ct_scan) and (h.icu_beds_available or 0) > 0


def _matches(h: HospitalCandidate, p: Patient) -> bool:
    return (
        _capable(h)
        and (not p.needs_neuro or bool(h.has_neurosurgery))
        and (not p.needs_blood or bool(h.has_blood_bank))
    )


def _hospitals_from(corridor_id: str, corridor: dict[str, Any], scene: dict[str, Any]) -> list[HospitalCandidate]:
    """The illustrative capabilities are treated as true here, so the router will score them."""
    fields = ("hospital_id", "name", "latitude", "longitude", "tpl_level", "has_ct_scan", "has_blood_bank",
              "has_neurosurgery", "icu_beds_available")
    return [
        HospitalCandidate(
            **{f: h[f] for f in fields},
            corridor_id=corridor_id,
            eta_minutes=scene["drive"][h["hospital_id"]][0],
            distance_km=scene["drive"][h["hospital_id"]][1],
        )
        for h in corridor["hospitals"]
    ]


def _pick(h: HospitalCandidate, p: Patient) -> dict[str, Any]:
    return {"hospital_id": h.hospital_id, "name": h.name, "tier": h.tpl_level.split(" ")[0],
            "drive_min": h.eta_minutes, "match": _matches(h, p)}


def _run_case(corridor_id: str, corridor: dict[str, Any], scene: dict[str, Any], p: Patient) -> dict[str, Any]:
    hospitals = _hospitals_from(corridor_id, corridor, scene)
    request = make_request(corridor_id, scene["latitude"], scene["longitude"], p)
    decision = route_to_tpl_hospital(request, extract_paramedic_vitals(request), hospitals)
    capable = [h for h in hospitals if _capable(h)]
    nearest = min(hospitals, key=lambda h: h.eta_minutes)
    nearest_capable = min(capable, key=lambda h: h.eta_minutes)
    nearest_match = min((h for h in hospitals if _matches(h, p)), key=lambda h: h.eta_minutes)
    nearest_tpl1 = min((h for h in capable if h.tpl_level.startswith("TPL-1")), key=lambda h: h.eta_minutes)
    return {
        "case_id": f"{scene['scene_id']}/{p.key}",
        "scene_id": scene["scene_id"],
        "patient": p.key,
        "router_recommendation": decision.recommendation,
        "router_rung": decision.decision_reasons[0].code,
        "nearest_tpl1_extra_min": round(nearest_tpl1.eta_minutes - nearest_match.eta_minutes, 1),
        "nearest_tpl1_within_limit": nearest_tpl1.eta_minutes - nearest.eta_minutes <= decision.max_bypass_minutes,
        "picks": {
            "router": _pick(decision.selected_hospital, p),
            "nearest": _pick(nearest, p),
            "second_in_file_order": _pick(hospitals[1], p),
            "nearest_with_ct_and_icu": _pick(nearest_capable, p),
            "nearest_with_what_patient_needs": _pick(nearest_match, p),
        },
        # Exact average over every capable hospital, so there is no luck in the random baseline.
        "random_capable": {
            "match_probability": sum(_matches(h, p) for h in capable) / len(capable),
            "mean_drive_min": sum(h.eta_minutes for h in capable) / len(capable),
        },
        "case_types": {
            "nearest_capable_lacks_a_needed_service": not _matches(nearest_capable, p),
            "nearest_match_is_tpl2_with_a_farther_tpl1": nearest_match.tpl_level.startswith("TPL-2"),
            "nearest_hospital_is_capable": _capable(nearest),
        },
    }


def _strategy(cases: list[dict[str, Any]], name: str) -> dict[str, Any]:
    n = len(cases)
    if name == "random_capable":
        matched = sum(c[name]["match_probability"] for c in cases)
        drive = sum(c[name]["mean_drive_min"] for c in cases)
    else:
        matched = sum(c["picks"][name]["match"] for c in cases)
        drive = sum(c["picks"][name]["drive_min"] for c in cases)
    return {"matched": round(matched, 1), "match_rate_pct": round(100 * matched / n, 1), "mean_drive_min": round(drive / n, 1)}


def _differences(cases: list[dict[str, Any]], baseline: str) -> dict[str, Any]:
    extra: list[float] = []
    out: dict[str, Any] = {
        "match_gained": [], "match_lost": [], "same_match_longer_drive": [], "same_match_not_longer": []
    }
    for c in cases:
        r, b = c["picks"]["router"], c["picks"][baseline]
        if r["hospital_id"] == b["hospital_id"]:
            continue
        if r["match"] != b["match"]:
            key = "match_gained" if r["match"] else "match_lost"
        else:
            key = "same_match_longer_drive" if r["drive_min"] > b["drive_min"] else "same_match_not_longer"
        if key == "same_match_longer_drive":
            extra.append(r["drive_min"] - b["drive_min"])
        out[key].append(c["case_id"])
    out["mean_extra_min_when_longer_for_same_match"] = round(sum(extra) / len(extra), 1) if extra else 0.0
    return out


def _farther_tpl1(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Cases where the nearest hospital with what the patient needs is a TPL-2, so a TPL-1 means a longer drive."""
    allowed = [c for c in cases if c["nearest_tpl1_within_limit"]]
    chosen = [c["nearest_tpl1_extra_min"] for c in allowed if c["picks"]["router"]["tier"] == "TPL-1"]
    passed = [c["nearest_tpl1_extra_min"] for c in allowed if c["picks"]["router"]["tier"] != "TPL-1"]
    return {
        "chosen": len(chosen),
        "not_chosen": len(passed),
        "beyond_limit": len(cases) - len(allowed),
        "largest_extra_min_when_chosen": max(chosen, default=None),
        "smallest_extra_min_when_not_chosen": min(passed, default=None),
    }


def _scenes_with_one_pick(cases: list[dict[str, Any]]) -> int:
    picks: dict[str, set[str]] = {}
    for c in cases:
        picks.setdefault(c["scene_id"], set()).add(c["picks"]["router"]["hospital_id"])
    return sum(len(p) == 1 for p in picks.values())


def run_realistic() -> dict[str, Any]:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    cases = [
        _run_case(cid, corridor, scene, p)
        for cid, corridor in data["corridors"].items()
        for scene in corridor["scenes"]
        for p in PATIENTS
    ]
    baselines = ("nearest", "second_in_file_order", "nearest_with_ct_and_icu", "nearest_with_what_patient_needs")
    names = ("router", *baselines, "random_capable")
    direct = [c for c in cases if c["router_recommendation"] == "DIRECT_TO_TRAUMA_CENTRE"]
    tier_cases = [c for c in cases if c["case_types"]["nearest_match_is_tpl2_with_a_farther_tpl1"]]
    return {
        "summary": {
            "cases": len(cases),
            "hospitals": sum(len(c["hospitals"]) for c in data["corridors"].values()),
            "scenes": sum(len(c["scenes"]) for c in data["corridors"].values()),
            "capability_status": "illustrative, unverified",
            "strategies": {name: _strategy(cases, name) for name in names},
            "by_patient": {
                p.key: {name: _strategy([c for c in cases if c["patient"] == p.key], name) for name in names}
                for p in PATIENTS
            },
            "case_coverage": {k: sum(c["case_types"][k] for c in cases) for k in cases[0]["case_types"]},
            "farther_tpl1": _farther_tpl1(tier_cases),
            "scenes_with_one_router_pick_for_all_patients": _scenes_with_one_pick(cases),
            # Mean drive where the router goes straight to its final hospital, so both drives end in the same kind of place.
            "direct_cases": {
                "cases": len(direct),
                **{n: _strategy(direct, n)["mean_drive_min"] for n in ("router", "nearest_with_what_patient_needs")},
            },
            "router_rungs": {r: sum(c["router_rung"] == r for c in cases) for r in RUNGS},
            "router_stabilise_first": sum(c["router_recommendation"] == "STABILISE_THEN_TRANSFER" for c in cases),
            "router_differs_from": {b: _differences(cases, b) for b in baselines},
        },
        "cases": cases,
    }
