"""
CodeZero reproducible evaluation benchmark.

Runs 100 deterministic simulated crash dispatches (4 stratified cohorts x 25)
through the real CodeZero engines (legal shield -> voice triage -> TPL router ->
eDAR compiler) and reports latency, routing safety, extrication, acoustic-gate
and eDAR metrics.

Usage (either works):
    python backend/benchmarks/run_eval.py      # from repo root
    python benchmarks/run_eval.py              # from backend/

Requires the backend dependencies (see backend/requirements.txt), e.g. run with
backend/.venv/Scripts/python.exe on Windows.

Determinism: all crash inputs are generated from a fixed seed, so every
classification / routing / extrication / fallback metric is identical across
runs. Latency figures are wall-clock measurements and vary by machine and load.
Certificate IDs, eDAR case IDs and timestamps are freshly generated each run.
"""

from __future__ import annotations

import json
import platform
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    import numpy as np

    from app.engines.edar_compiler import (
        ASSUMED_MANUAL_ENTRY_MIN,
        NOT_RECORDED,
        UNMAPPED,
        compile_edar_police_report,
    )
    from app.engines.legal_shield import generate_good_samaritan_pass
    from app.engines.tpl_router import is_trauma_capable, load_corridor_hospitals, route_to_tpl_hospital
    from app.engines.voice_triage import (
        FALLBACK_EXTRACTION_CONFIDENCE,
        SPEECH_CLARITY_THRESHOLD,
        extract_paramedic_vitals,
    )
    from app.models.schemas import CrashTriggerRequest
    from benchmarks.realistic_eval import run_realistic
except ImportError as exc:  # pragma: no cover - environment guard
    sys.stderr.write(
        f"[run_eval] Missing backend dependency: {exc}\n"
        "Install with: pip install -r backend/requirements.txt "
        "(or run using backend/.venv/Scripts/python.exe)\n"
    )
    sys.exit(2)

SEED = 2027
DISPATCHES_PER_COHORT = 25
RESULTS_PATH = Path(__file__).resolve().parent / "eval_results.json"
IST = timezone(timedelta(hours=5, minutes=30))

CORRIDORS: dict[str, dict[str, Any]] = {
    "NH-48_CHENNAI": {"lat": 12.9675, "lon": 79.9419, "language": "Tamil"},
    "NH-16_ODISHA": {"lat": 20.1825, "lon": 85.6164, "language": "Odia"},
}

EDAR_CORE_FIELDS: tuple[str, ...] = (
    "edar_case_id",
    "incident_timestamp_ist",
    "state_code",
    "police_station_jurisdiction",
    "corridor_highway_code",
    "highway_km_marker",
    "gps_latitude",
    "gps_longitude",
    "highway_geometry_context",
    "road_surface_and_weather",
    "vehicle_involvement_type",
    "collision_mechanism",
    "impact_telemetry_peak_g",
    "injury_severity_classification",
    "receiving_trauma_centre",
    "good_samaritan_certificate_ref",
    "sanjaya_blackspot_flag",
    "extrication_and_rescue_flag",
)

COHORT_DESCRIPTIONS: dict[str, str] = {
    "A": "Moderate/Urgent urban & highway crashes (clarity 65-92%, 3.8-5.8G)",
    "B": "Critical two-wheeler crashes, clear paramedic notes (clarity 55-86%, 6.5-8.2G)",
    "C": "Heavy-truck entrapment, NH-48 & NH-16 (clarity 48-78%, 8.0-10.5G)",
    "D": "Rainstorm / dense highway traffic low speech clarity (clarity 10-32%, 6.2-8.5G)",
}


# --------------------------------------------------------------------------- #
# Deterministic cohort generation
# --------------------------------------------------------------------------- #
class CohortGenerator:
    def __init__(self, seed: int) -> None:
        self.rng = np.random.default_rng(seed)

    def uniform(self, lo: float, hi: float, ndigits: int = 1) -> float:
        return round(float(self.rng.uniform(lo, hi)), ndigits)

    def integer(self, lo: int, hi_inclusive: int) -> int:
        return int(self.rng.integers(lo, hi_inclusive + 1))

    def choice(self, options: list[Any]) -> Any:
        return options[int(self.rng.integers(0, len(options)))]

    def chance(self, p: float) -> bool:
        return bool(self.rng.random() < p)

    def coords(self, corridor_id: str) -> tuple[float, float]:
        base = CORRIDORS[corridor_id]
        return (
            round(base["lat"] + float(self.rng.uniform(-0.02, 0.02)), 6),
            round(base["lon"] + float(self.rng.uniform(-0.02, 0.02)), 6),
        )

    def demographic(self, age_lo: int, age_hi: int) -> str:
        return f"{self.choice(['Male', 'Female'])} ~{self.integer(age_lo, age_hi)}"

    # Cohort A: moderate / urgent ------------------------------------------ #
    def cohort_a(self, idx: int) -> CrashTriggerRequest:
        corridor = "NH-48_CHENNAI" if idx % 2 == 0 else "NH-16_ODISHA"
        lat, lon = self.coords(corridor)
        injury = self.choice(
            [
                "minor forearm laceration",
                "suspected wrist fracture",
                "superficial abrasions with mild bleeding",
                "chest wall contusion with rib pain",
                "ankle sprain and knee abrasion",
            ]
        )
        sbp = self.integer(108, 138)
        dbp = self.integer(68, 88)
        note = f"{self.demographic(19, 64)}, GCS {self.integer(13, 15)}, {injury}, BP {sbp}/{dbp}"
        return CrashTriggerRequest(
            corridor_id=corridor,
            latitude=lat,
            longitude=lon,
            peak_g_force=self.uniform(3.8, 5.8),
            vehicle_type=self.choice(["Four-Wheeler-Car", "Auto-Rickshaw", "Two-Wheeler", "Light-Commercial-Van"]),
            rollover_detected=False,
            caller_language=CORRIDORS[corridor]["language"],
            caller_transcript="Accident on the highway, one person hurt but talking and awake.",
            paramedic_transcript=note,
            speech_clarity_ratio=self.uniform(0.65, 0.92, ndigits=2),
            weather_condition=self.choice(["Clear", "Overcast", "Light Haze"]),
            scenario_id=f"EVAL-A-{idx:02d}",
        )

    # Cohort B: critical two-wheeler ---------------------------------------- #
    def cohort_b(self, idx: int) -> CrashTriggerRequest:
        corridor = "NH-48_CHENNAI" if idx % 2 == 0 else "NH-16_ODISHA"
        lat, lon = self.coords(corridor)
        primary = self.choice(
            [
                "severe head bleed",
                "head injury with scalp bleeding",
                "suspected cervical spine injury",
                "abdominal tenderness, internal bleed suspected",
            ]
        )
        secondary = self.choice(
            ["suspected femur fracture", "suspected pelvic fracture", "rib fracture", "no obvious limb deformity"]
        )
        sbp = self.integer(72, 108)
        dbp = self.integer(42, 70)
        note = f"{self.demographic(17, 55)}, GCS {self.integer(5, 11)}, {primary}, {secondary}, BP {sbp}/{dbp}"
        return CrashTriggerRequest(
            corridor_id=corridor,
            latitude=lat,
            longitude=lon,
            peak_g_force=self.uniform(6.5, 8.2),
            vehicle_type="Two-Wheeler",
            rollover_detected=self.chance(0.6),
            caller_language=CORRIDORS[corridor]["language"],
            caller_transcript="Bike accident, rider thrown off, lying on road and not responding properly.",
            paramedic_transcript=note,
            speech_clarity_ratio=self.uniform(0.55, 0.86, ndigits=2),
            weather_condition=self.choice(["Clear", "Clear Night", "Overcast"]),
            scenario_id=f"EVAL-B-{idx:02d}",
        )

    # Cohort C: heavy-truck entrapment -------------------------------------- #
    def cohort_c(self, idx: int) -> CrashTriggerRequest:
        corridor = "NH-48_CHENNAI" if idx % 2 == 0 else "NH-16_ODISHA"
        lat, lon = self.coords(corridor)
        injury = self.choice(
            [
                "steering column entrapment, suspected thoracic crush injury",
                "driver pinned in cabin, suspected pelvic fracture",
                "trapped below dashboard, suspected femur fracture and chest trauma",
            ]
        )
        sbp = self.integer(76, 108)
        dbp = self.integer(44, 70)
        note = f"{self.demographic(24, 58)}, GCS {self.integer(6, 13)}, {injury}, severe bleeding, BP {sbp}/{dbp}"
        return CrashTriggerRequest(
            corridor_id=corridor,
            latitude=lat,
            longitude=lon,
            peak_g_force=self.uniform(8.0, 10.5),
            vehicle_type="Heavy-Truck-Collision",
            rollover_detected=self.chance(0.25),
            caller_language=CORRIDORS[corridor]["language"],
            caller_transcript="Big truck crash, the driver is trapped inside the cabin!",
            paramedic_transcript=note,
            speech_clarity_ratio=self.uniform(0.48, 0.78, ndigits=2),
            weather_condition=self.choice(["Clear", "Humid Overcast", "Dusty Crosswind"]),
            scenario_id=f"EVAL-C-{idx:02d}",
        )

    # Cohort D: acoustic interference --------------------------------------- #
    def cohort_d(self, idx: int) -> CrashTriggerRequest:
        corridor = "NH-48_CHENNAI" if idx % 2 == 0 else "NH-16_ODISHA"
        lat, lon = self.coords(corridor)
        return CrashTriggerRequest(
            corridor_id=corridor,
            latitude=lat,
            longitude=lon,
            peak_g_force=self.uniform(6.2, 8.5),
            vehicle_type=self.choice(["Two-Wheeler", "Four-Wheeler-Car", "Auto-Rickshaw"]),
            rollover_detected=self.chance(0.5),
            caller_language=CORRIDORS[corridor]["language"],
            caller_transcript="[LOW SPEECH CLARITY — RAIN & HIGHWAY TRAFFIC] ...accident... [MASKED] ...blood...",
            paramedic_transcript="[LOW SPEECH CLARITY] ...GCS ... [MASKED] ...BP 1.. / ..",
            speech_clarity_ratio=self.uniform(0.10, 0.32, ndigits=2),
            weather_condition=self.choice(["Heavy Monsoon Downpour", "Thunderstorm + Dense Highway Traffic"]),
            scenario_id=f"EVAL-D-{idx:02d}",
        )


def build_dataset(seed: int) -> list[tuple[str, CrashTriggerRequest]]:
    gen = CohortGenerator(seed)
    builders = {"A": gen.cohort_a, "B": gen.cohort_b, "C": gen.cohort_c, "D": gen.cohort_d}
    dataset: list[tuple[str, CrashTriggerRequest]] = []
    for cohort, builder in builders.items():
        for i in range(DISPATCHES_PER_COHORT):
            dataset.append((cohort, builder(i)))
    return dataset


# --------------------------------------------------------------------------- #
# Pipeline execution (mirrors app.main._execute_crash_pipeline, minus WS broadcast)
# --------------------------------------------------------------------------- #
def execute_pipeline(request: CrashTriggerRequest) -> dict[str, Any]:
    stage_ms: dict[str, float] = {}
    t0 = time.perf_counter()

    incident_id = f"CZ-{request.corridor_id.split('_')[0]}-{uuid.uuid4().hex[:6].upper()}"
    gs_pass = generate_good_samaritan_pass(request=request, incident_id=incident_id)
    t1 = time.perf_counter()
    stage_ms["legal_shield"] = (t1 - t0) * 1000

    vitals = extract_paramedic_vitals(request=request)
    t2 = time.perf_counter()
    stage_ms["voice_triage"] = (t2 - t1) * 1000

    routing = route_to_tpl_hospital(request=request, vitals=vitals)
    t3 = time.perf_counter()
    stage_ms["tpl_router"] = (t3 - t2) * 1000

    edar = compile_edar_police_report(
        request=request,
        good_samaritan_pass=gs_pass,
        vitals=vitals,
        selected_hospital=routing.selected_hospital,
        extrication_dispatched=routing.extrication_unit_dispatched,
    )
    t4 = time.perf_counter()
    stage_ms["edar_compiler"] = (t4 - t3) * 1000

    return {
        "incident_id": incident_id,
        "gs_pass": gs_pass,
        "vitals": vitals,
        "routing": routing,
        "edar": edar,
        "total_ms": (t4 - t0) * 1000,
        "stage_ms": stage_ms,
    }


def _is_populated(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip()) and value not in (UNMAPPED, NOT_RECORDED)
    return True


def _is_unsafe_for_critical(h: Any) -> bool:
    return (not h.has_ct_scan) or h.icu_beds_available <= 0


RULE_CONFORMANCE_NOTE = (
    "Share of CRITICAL cases sent to a hospital listed with CT and an open ICU bed. A synthetic, partly circular "
    "check that the router follows its own rule on 6 demo hospitals. It is not clinical evidence."
)

# Simple strategies to compare with the router. Each picks one hospital from a corridor's list.
BASELINES = {
    "nearest": lambda hs: min(hs, key=lambda h: h.eta_minutes),
    "second_in_file_order": lambda hs: hs[1],
    "nearest_with_ct_and_icu": lambda hs: min(filter(is_trauma_capable, hs), key=lambda h: h.eta_minutes),
}


def _strategy_result(chosen: list[Any]) -> dict[str, Any]:
    ok = sum(1 for h in chosen if is_trauma_capable(h))
    return {
        "conforming": ok,
        "rate_pct": _pct(ok, len(chosen)),
        "mean_drive_min": round(float(np.mean([h.eta_minutes for h in chosen])), 1),
        "sent_to_tpl1": sum(1 for h in chosen if h.tpl_level == "TPL-1 (Apex Trauma)"),
    }


def _pct(num: int, den: int) -> float | None:
    return round(100.0 * num / den, 1) if den else None


def _latency_stats(values: list[float]) -> dict[str, float]:
    arr = np.asarray(values, dtype=float)
    return {
        "mean_ms": round(float(arr.mean()), 3),
        "p50_ms": round(float(np.percentile(arr, 50)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "max_ms": round(float(arr.max()), 3),
    }


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
def run_evaluation() -> dict[str, Any]:
    dataset = build_dataset(SEED)

    # Warm-up (imports, JSON file cache, regex compilation) - excluded from stats.
    execute_pipeline(dataset[0][1])

    records: list[dict[str, Any]] = []
    chosen: dict[str, list[Any]] = {"router": [], **{name: [] for name in BASELINES}}
    totals: list[float] = []
    stage_samples: dict[str, list[float]] = {
        "legal_shield": [], "voice_triage": [], "tpl_router": [], "edar_compiler": []
    }

    for cohort, req in dataset:
        out = execute_pipeline(req)
        vitals, routing, edar = out["vitals"], out["routing"], out["edar"]
        sel = routing.selected_hospital

        totals.append(out["total_ms"])
        for k, v in out["stage_ms"].items():
            stage_samples[k].append(v)

        unsafe = [h for h in routing.hospital_candidates if _is_unsafe_for_critical(h)]
        unsafe_all_bypassed = all(h.status == "REJECTED" and not h.selected for h in unsafe)
        selected_is_safe_trauma = (
            sel.tpl_level in ("TPL-1 (Apex Trauma)", "TPL-2 (District Trauma)")
            and sel.has_ct_scan
            and sel.icu_beds_available > 0
        )
        if vitals.iss_risk_tier == "CRITICAL":
            chosen["router"].append(sel)
            corridor_hospitals = load_corridor_hospitals(req.corridor_id)
            for name, pick in BASELINES.items():
                chosen[name].append(pick(corridor_hospitals))
        vtype = req.vehicle_type.lower()
        rule_expects_extrication = ("heavy" in vtype and "truck" in vtype) or vitals.entrapment_reported
        edar_fields = sum(1 for f in EDAR_CORE_FIELDS if _is_populated(getattr(edar, f)))

        records.append(
            {
                "scenario_id": req.scenario_id,
                "cohort": cohort,
                "corridor_id": req.corridor_id,
                "vehicle_type": req.vehicle_type,
                "peak_g_force": req.peak_g_force,
                "rollover_detected": req.rollover_detected,
                "speech_clarity_ratio": req.speech_clarity_ratio,
                "gt_critical": cohort in ("B", "C", "D"),
                "gt_heavy_entrapment": cohort == "C",
                "gt_low_speech_clarity": req.speech_clarity_ratio < SPEECH_CLARITY_THRESHOLD,
                "pred_iss_risk_tier": vitals.iss_risk_tier,
                "pred_gcs": vitals.consciousness_gcs,
                "pred_bp": vitals.blood_pressure,
                "extraction_confidence": vitals.extraction_confidence,
                "fallback_triggered": vitals.fallback_triggered,
                "selected_hospital": sel.name,
                "selected_tpl_level": sel.tpl_level,
                "selected_routing_score": sel.routing_score,
                "unsafe_facilities_on_corridor": len(unsafe),
                "unsafe_facilities_bypassed": unsafe_all_bypassed,
                "selected_is_safe_trauma_centre": selected_is_safe_trauma,
                "extrication_dispatched": routing.extrication_unit_dispatched,
                "rule_expects_extrication": rule_expects_extrication,
                "edar_fields_populated": edar_fields,
                "latency_ms": round(out["total_ms"], 3),
            }
        )

    n = len(records)

    # --- Rule-conformance on CRITICAL trauma (engine-classified), with baselines ---
    strategies = {name: _strategy_result(hospitals) for name, hospitals in chosen.items()}

    # --- Triage tier fidelity vs cohort ground truth ---
    gt_crit = [r for r in records if r["gt_critical"]]
    under_triaged = [r for r in gt_crit if r["pred_iss_risk_tier"] != "CRITICAL"]
    cohort_a = [r for r in records if r["cohort"] == "A"]
    a_over_critical = [r for r in cohort_a if r["pred_iss_risk_tier"] == "CRITICAL"]
    non_critical = [r for r in records if r["pred_iss_risk_tier"] != "CRITICAL"]
    non_critical_to_tpl1 = [r for r in non_critical if r["selected_tpl_level"] == "TPL-1 (Apex Trauma)"]

    # --- Extrication (ground truth: Cohort C heavy entrapment) ---
    tp = sum(1 for r in records if r["gt_heavy_entrapment"] and r["extrication_dispatched"])
    fn = sum(1 for r in records if r["gt_heavy_entrapment"] and not r["extrication_dispatched"])
    fp = sum(1 for r in records if not r["gt_heavy_entrapment"] and r["extrication_dispatched"])
    tn = sum(1 for r in records if not r["gt_heavy_entrapment"] and not r["extrication_dispatched"])
    rule_conform = sum(1 for r in records if r["extrication_dispatched"] == r["rule_expects_extrication"])

    # --- Acoustic gate ---
    cohort_d = [r for r in records if r["cohort"] == "D"]
    cohort_abc = [r for r in records if r["cohort"] in ("A", "B", "C")]
    d_fallback = sum(1 for r in cohort_d if r["fallback_triggered"])
    d_conf_ok = sum(1 for r in cohort_d if r["extraction_confidence"] == FALLBACK_EXTRACTION_CONFIDENCE)
    abc_false_fallback = sum(1 for r in cohort_abc if r["fallback_triggered"])

    # Boundary probes (NOT part of the 100): verify fallback is strictly "< 0.35".
    probe_results = []
    probe_base = dataset[0][1]
    for clarity in (0.34, 0.35, 0.36):
        probe_req = probe_base.model_copy(update={"speech_clarity_ratio": clarity, "scenario_id": f"PROBE-{clarity}"})
        pv = extract_paramedic_vitals(probe_req)
        probe_results.append(
            {"speech_clarity_ratio": clarity, "fallback_triggered": pv.fallback_triggered,
             "extraction_confidence": pv.extraction_confidence}
        )

    # --- eDAR ---
    total_fields = sum(r["edar_fields_populated"] for r in records)
    full_packets = sum(1 for r in records if r["edar_fields_populated"] == len(EDAR_CORE_FIELDS))

    per_cohort = {}
    for c in ("A", "B", "C", "D"):
        rows = [r for r in records if r["cohort"] == c]
        tiers: dict[str, int] = {}
        for r in rows:
            tiers[r["pred_iss_risk_tier"]] = tiers.get(r["pred_iss_risk_tier"], 0) + 1
        per_cohort[c] = {
            "description": COHORT_DESCRIPTIONS[c],
            "n": len(rows),
            "tier_distribution": dict(sorted(tiers.items())),
            "fallback_triggered": sum(1 for r in rows if r["fallback_triggered"]),
            "extrication_dispatched": sum(1 for r in rows if r["extrication_dispatched"]),
            "latency": _latency_stats([r["latency_ms"] for r in rows]),
        }

    summary = {
        "total_incidents_evaluated": n,
        "latency_end_to_end": _latency_stats(totals),
        "latency_per_stage_mean_ms": {k: round(float(np.mean(v)), 3) for k, v in stage_samples.items()},
        "rule_conformance": {
            "critical_incidents": len(chosen["router"]),
            "conforming": strategies["router"]["conforming"],
            "rate_pct": strategies["router"]["rate_pct"],
            "strategies": strategies,
            "note": RULE_CONFORMANCE_NOTE,
        },
        "triage_fidelity": {
            "ground_truth_critical_incidents": len(gt_crit),
            "under_triaged_count": len(under_triaged),
            "under_triage_rate_pct": _pct(len(under_triaged), len(gt_crit)),
            "under_triaged_ids": [r["scenario_id"] for r in under_triaged],
            "cohort_a_classified_critical": len(a_over_critical),
            "non_critical_routed_to_tpl1": len(non_critical_to_tpl1),
            "non_critical_total": len(non_critical),
        },
        "extrication": {
            "true_positive": tp, "false_negative": fn, "false_positive": fp, "true_negative": tn,
            "sensitivity_pct": _pct(tp, tp + fn),
            "specificity_pct": _pct(tn, tn + fp),
            "accuracy_pct": _pct(tp + tn, n),
            "rule_conformance_pct": _pct(rule_conform, n),
            "false_positive_ids": [
                r["scenario_id"] for r in records
                if not r["gt_heavy_entrapment"] and r["extrication_dispatched"]
            ],
        },
        "speech_clarity_fallback": {
            "threshold_ratio": SPEECH_CLARITY_THRESHOLD,
            "cohort_d_fallback_rate_pct": _pct(d_fallback, len(cohort_d)),
            "cohort_d_confidence_054_pct": _pct(d_conf_ok, len(cohort_d)),
            "cohorts_abc_false_fallback_rate_pct": _pct(abc_false_fallback, len(cohort_abc)),
            "boundary_probes": probe_results,
        },
        "edar": {
            "fields_populated": total_fields,
            "fields_possible": n * len(EDAR_CORE_FIELDS),
            "full_18_of_18_packets": full_packets,
            "assumed_manual_entry_min": ASSUMED_MANUAL_ENTRY_MIN,
        },
        "per_cohort": per_cohort,
    }
    realistic = run_realistic()
    summary["realistic_routing"] = realistic["summary"]

    return {
        "meta": {
            "benchmark": "CodeZero Emergency Dispatch Evaluation",
            "seed": SEED,
            "generated_at_ist": datetime.now(IST).isoformat(timespec="seconds"),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "numpy": np.__version__,
            "notes": [
                "Synthetic, seeded inputs evaluated against the static 6-hospital hospitals_tpl.json dataset.",
                "Latency is in-process engine time only (no network, ASR, or WebSocket I/O); varies by machine.",
                "Ground-truth labels are cohort-derived (B/C/D = critical, C = heavy entrapment), not clinical outcomes.",
                "Extrication accuracy is circular: every Cohort C case is a heavy truck and the rule checks for heavy trucks.",
                f"Rule-conformance: {RULE_CONFORMANCE_NOTE}",
                "Baselines: picking the nearest hospital with CT and ICU conforms by definition, and the 2nd hospital in "
                "each demo file is always the apex centre. This dataset cannot show the router is better than either.",
                f"Manual entry time is an assumption ({ASSUMED_MANUAL_ENTRY_MIN} min per report), not a measurement or a saving shown by this test.",
            ],
        },
        "summary": summary,
        "incidents": records,
        "realistic_routing_cases": realistic["cases"],
    }


# --------------------------------------------------------------------------- #
# Console report (ASCII-only for Windows console compatibility)
# --------------------------------------------------------------------------- #
def print_report(results: dict[str, Any]) -> None:
    s = results["summary"]
    m = results["meta"]
    W = 78

    def line(ch: str = "-") -> None:
        print(ch * W)

    def row(label: str, value: Any) -> None:
        print(f"  {label:<52}{str(value):>24}")

    line("=")
    print("  CODEZERO EVALUATION BENCHMARK  |  IIT Madras RSIC 2027 - Theme 03")
    print(f"  seed={m['seed']}  python={m['python']}  numpy={m['numpy']}  {m['generated_at_ist']}")
    line("=")

    row("Total simulated incidents evaluated", s["total_incidents_evaluated"])
    line()
    print("  END-TO-END PIPELINE LATENCY (in-process, 4 engines)")
    lat = s["latency_end_to_end"]
    for k in ("mean_ms", "p50_ms", "p95_ms", "max_ms"):
        row(f"  {k}", f"{lat[k]:.3f} ms")
    for k, v in s["latency_per_stage_mean_ms"].items():
        row(f"  stage mean: {k}", f"{v:.3f} ms")
    line()
    print("  RULE-CONFORMANCE (CRITICAL cases; synthetic, partly circular, not clinical evidence)")
    rc = s["rule_conformance"]
    for name, r in rc["strategies"].items():
        row(f"  {name}", f"{r['rate_pct']}% ({r['conforming']}/{rc['critical_incidents']}), {r['mean_drive_min']} min")
    real = s["realistic_routing"]
    print(f"  REALISTIC SET ({real['hospitals']} real hospitals, {real['cases']} cases; capabilities {real['capability_status']})")
    for name, r in real["strategies"].items():
        row(f"  {name}", f"match {r['match_rate_pct']}%, {r['mean_drive_min']} min")
    for name, d in real["router_differs_from"].items():
        row(f"  router vs {name}", f"+{len(d['match_gained'])} / -{len(d['match_lost'])} matches")
    row("  Scenes where all patients got the same hospital",
        f"{real['scenes_with_one_router_pick_for_all_patients']}/{real['scenes']}")
    line()
    tf = s["triage_fidelity"]
    row("  Under-triage (B/C/D not tagged CRITICAL)",
        f"{tf['under_triage_rate_pct']}% ({tf['under_triaged_count']}/{tf['ground_truth_critical_incidents']})")
    row("  Cohort A tagged CRITICAL (over-triage)", f"{tf['cohort_a_classified_critical']}/25")
    row("  Non-critical incidents routed to TPL-1",
        f"{tf['non_critical_routed_to_tpl1']}/{tf['non_critical_total']}")
    line()
    print("  VEERA HEAVY-ENTRAPMENT EXTRICATION TRIGGER (ground truth = Cohort C)")
    ex = s["extrication"]
    row("  Sensitivity (Cohort C dispatched)", f"{ex['sensitivity_pct']}% ({ex['true_positive']}/{ex['true_positive'] + ex['false_negative']})")
    row("  Specificity (A/B/D not dispatched)", f"{ex['specificity_pct']}% ({ex['true_negative']}/{ex['true_negative'] + ex['false_positive']})")
    row("  Overall accuracy", f"{ex['accuracy_pct']}%")
    row("  Conformance to rule (truck OR reported entrapment)", f"{ex['rule_conformance_pct']}%")
    line()
    print(f"  SPEECH-BAND CLARITY FALLBACK (< {int(s['speech_clarity_fallback']['threshold_ratio'] * 100)}% 300-3400 Hz ratio)")
    ag = s["speech_clarity_fallback"]
    row("  Cohort D fallback trigger rate", f"{ag['cohort_d_fallback_rate_pct']}%")
    row("  Cohort D confidence pinned at 0.54", f"{ag['cohort_d_confidence_054_pct']}%")
    row("  Cohorts A-C false-fallback rate (>= 35%)", f"{ag['cohorts_abc_false_fallback_rate_pct']}%")
    probes = ", ".join(
        f"{int(round(p['speech_clarity_ratio'] * 100))}%->{'FB' if p['fallback_triggered'] else 'ok'}" for p in ag["boundary_probes"]
    )
    row("  Boundary probes", probes)
    line()
    print("  eDAR / iRAD AUTO-COMPILATION")
    ed = s["edar"]
    row("  Fields auto-populated", f"{ed['fields_populated']}/{ed['fields_possible']}")
    row("  Packets with 18/18 fields", f"{ed['full_18_of_18_packets']}/{s['total_incidents_evaluated']}")
    row("  Est. manual entry per report (assumption)", f"~{ed['assumed_manual_entry_min']} min")
    line()
    print("  PER-COHORT BREAKDOWN")
    print(f"  {'Cohort':<8}{'Tier distribution':<38}{'Fallback':>10}{'Extric.':>10}{'p95 ms':>10}")
    for c, pc in s["per_cohort"].items():
        tiers = ", ".join(f"{k}:{v}" for k, v in pc["tier_distribution"].items())
        print(f"  {c:<8}{tiers:<38}{pc['fallback_triggered']:>10}{pc['extrication_dispatched']:>10}"
              f"{pc['latency']['p95_ms']:>10.3f}")
    for c, pc in s["per_cohort"].items():
        print(f"    {c}: {pc['description']}")
    line()
    print("  CAVEATS")
    for note in m["notes"]:
        print(f"   - {note}")
    if tf["under_triaged_ids"]:
        print(f"   - Under-triaged incidents: {', '.join(tf['under_triaged_ids'])}")
    if ex["false_positive_ids"]:
        print(f"   - Extrication sent outside Cohort C: {', '.join(ex['false_positive_ids'])}")
    line("=")
    try:
        shown = RESULTS_PATH.relative_to(Path.cwd())
    except ValueError:
        shown = RESULTS_PATH
    print(f"  Results saved to: {shown}")
    line("=")


def main() -> int:
    results = run_evaluation()
    RESULTS_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print_report(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
