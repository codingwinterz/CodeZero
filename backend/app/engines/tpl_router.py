from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from app.models.schemas import (
    CrashTriggerRequest,
    ERPrepChecklistItem,
    HospitalCandidate,
    ParamedicVitals,
)

HOSPITALS_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "hospitals_tpl.json"

TPL_BASE_SCORES: dict[str, float] = {
    "TPL-1 (Apex Trauma)": 56.0,
    "TPL-2 (District Trauma)": 34.0,
    "PHC / Basic Clinic": 10.0,
}


@dataclass
class TPLRoutingDecision:
    selected_hospital: HospitalCandidate
    hospital_candidates: list[HospitalCandidate]
    extrication_unit_dispatched: bool
    extrication_reason: Optional[str]
    er_prep_checklist: list[ERPrepChecklistItem]
    projected_door_to_ct_mins: float


def load_corridor_hospitals(corridor_id: str) -> list[HospitalCandidate]:
    """Load hospital candidates for a corridor from hospitals_tpl.json."""
    with HOSPITALS_DATA_PATH.open("r", encoding="utf-8") as handle:
        raw_catalog: dict[str, list[dict]] = json.load(handle)

    if corridor_id not in raw_catalog:
        available = ", ".join(sorted(raw_catalog.keys()))
        raise ValueError(f"Unsupported corridor_id '{corridor_id}'. Available: {available}")

    return [HospitalCandidate.model_validate(item) for item in raw_catalog[corridor_id]]


def _needs_neurosurgery(vitals: ParamedicVitals) -> bool:
    injury_blob = " ".join(vitals.suspected_injuries).lower()
    return (
        vitals.consciousness_gcs <= 9
        or "brain" in injury_blob
        or "head" in injury_blob
        or "tbi" in injury_blob
        or "spinal" in injury_blob
    )


def _evaluate_extrication(request: CrashTriggerRequest) -> tuple[bool, Optional[str]]:
    vehicle_lower = request.vehicle_type.lower()
    is_heavy_truck = (
        "heavy-truck-collision" in vehicle_lower
        or ("heavy" in vehicle_lower and "truck" in vehicle_lower)
    )
    high_g = request.peak_g_force >= 8.0

    if is_heavy_truck and high_g:
        return (
            True,
            (
                f"Heavy-Truck-Collision ({request.peak_g_force:.1f}G >= 8.0G threshold): "
                "Dispatched NHAI Hydraulic Rescue & Extrication Unit (spreaders/cutters) "
                "in parallel with ALS 108 ambulance."
            ),
        )
    if is_heavy_truck:
        return (
            True,
            (
                f"Heavy-Truck-Collision detected ({request.peak_g_force:.1f}G): "
                "Dispatched NHAI Hydraulic Extrication Unit for commercial cabin pinning risk."
            ),
        )
    if high_g:
        return (
            True,
            (
                f"Extreme deceleration telemetry ({request.peak_g_force:.1f}G >= 8.0G threshold): "
                "Dispatched Hydraulic Extrication & Structural Rescue Unit."
            ),
        )
    return False, None


def _build_er_prep_checklist(
    request: CrashTriggerRequest,
    vitals: ParamedicVitals,
    selected_hospital: HospitalCandidate,
    extrication_dispatched: bool,
) -> list[ERPrepChecklistItem]:
    """Generate a tailored 4-item hospital ER pre-arrival activation checklist."""
    eta_int = max(2, int(round(selected_hospital.eta_minutes)))
    injury_blob = " ".join(vitals.suspected_injuries).lower()

    # Item 1: Trauma Bay & 24/7 CT Scan Pre-Lock
    if "brain" in injury_blob or "head" in injury_blob or vitals.consciousness_gcs <= 10:
        ct_protocol = "Head + Cervical Spine + Pan-Scan Trauma CT"
    elif "thoracic" in injury_blob or "pelvic" in injury_blob:
        ct_protocol = "Contrast Whole-Body Trauma CT (Thorax/Abdomen/Pelvis)"
    else:
        ct_protocol = "Rapid Polytrauma Pan-Scan CT + eFAST Ultrasound"

    item_1 = ERPrepChecklistItem(
        item_id="ER-CHK-01",
        category="Trauma Bay & 24/7 Imaging",
        action=(
            f"Clear Red-Zone Trauma Bay 1 at {selected_hospital.name} and lock 24/7 CT gantry "
            f"for immediate {ct_protocol} on ambulance arrival (ETA {eta_int} min)."
        ),
        priority="STAT",
        assigned_unit="Emergency Medicine & Trauma Radiology",
        lead_time_minutes=max(2, eta_int - 4),
        status="DISPATCHED",
    )

    # Item 2: Blood Bank & Hemorrhage Control
    if vitals.bleeding_severity in ("SEVERE", "CRITICAL_SUSPECTED") or "88/" in vitals.blood_pressure or "84/" in vitals.blood_pressure:
        blood_action = (
            "Activate Massive Transfusion Protocol (MTP): stage 4 units O-Negative PRBC, "
            "2 units FFP, rapid infuser, and 1g IV Tranexamic Acid (TXA) at trauma bay."
        )
        blood_priority = "STAT"
    else:
        blood_action = (
            "Reserve 2 units O-Negative PRBC at Blood Bank cross-match desk and stage "
            "large-bore IV crystalloid warmers with TXA standby."
        )
        blood_priority = "HIGH"

    item_2 = ERPrepChecklistItem(
        item_id="ER-CHK-02",
        category="Blood Bank & Hemorrhage Control",
        action=blood_action,
        priority=blood_priority,
        assigned_unit="24/7 Blood Bank & Resuscitation Nursing",
        lead_time_minutes=max(3, eta_int - 3),
        status="DISPATCHED",
    )

    # Item 3: Specialty Surgical Team Activation
    teams: list[str] = []
    if _needs_neurosurgery(vitals) and selected_hospital.has_neurosurgery:
        teams.append("Neurosurgery Attending (ICP/Craniotomy OR Standby)")
    if "femur" in injury_blob or "pelvic" in injury_blob or "long-bone" in injury_blob:
        teams.append("Orthopedic Trauma Team (Pelvic Binder / Traction)")
    if "thoracic" in injury_blob or "crush" in injury_blob:
        teams.append("Cardiothoracic & General Trauma Surgery (Chest Tube / Thoracotomy Tray)")
    if not teams:
        teams.append("General Trauma Surgery & ICU Critical Care Team")

    item_3 = ERPrepChecklistItem(
        item_id="ER-CHK-03",
        category="Specialty Surgical Activation",
        action=(
            f"Pre-alert {', '.join(teams)} and reserve 1 of {selected_hospital.icu_beds_available} "
            f"open Trauma ICU beds for {vitals.iss_risk_tier}-tier admission."
        ),
        priority="STAT" if vitals.iss_risk_tier == "CRITICAL" else "HIGH",
        assigned_unit="Trauma Surgery & ICU Bed Control",
        lead_time_minutes=max(3, eta_int - 2),
        status="DISPATCHED",
    )

    # Item 4: Airway, Extrication Handoff, or Fallback Re-Verification
    if extrication_dispatched:
        handoff_action = (
            f"Stage Rapid Sequence Intubation (RSI), crush-syndrome hyperkalemia kit, and "
            f"open live telemetry bridge with NHAI Hydraulic Extrication Unit ({request.peak_g_force:.1f}G impact)."
        )
        handoff_unit = "Anesthesiology & Field Extrication Liaison"
    elif vitals.fallback_triggered:
        handoff_action = (
            f"Low speech-band clarity ({int(round(request.speech_clarity_ratio * 100))}%): execute immediate "
            f"ATLS primary survey, manual GCS & BP re-verification, and C-spine immobilization at door."
        )
        handoff_unit = "Trauma Triage Lead & Anesthesiology"
    else:
        handoff_action = (
            f"Stage RSI airway cart (GCS {vitals.consciousness_gcs}), cervical collar verification, "
            f"and direct ambulance-to-bay warm handoff bypassing ER registration desk."
        )
        handoff_unit = "Anesthesiology & Trauma Triage Lead"

    item_4 = ERPrepChecklistItem(
        item_id="ER-CHK-04",
        category="Airway & Pre-Hospital Handoff",
        action=handoff_action,
        priority="STAT" if (vitals.consciousness_gcs <= 9 or extrication_dispatched) else "HIGH",
        assigned_unit=handoff_unit,
        lead_time_minutes=max(2, eta_int - 5),
        status="DISPATCHED",
    )

    return [item_1, item_2, item_3, item_4]


def route_to_tpl_hospital(
    request: CrashTriggerRequest,
    vitals: ParamedicVitals,
    override_candidates: Optional[list[HospitalCandidate]] = None,
) -> TPLRoutingDecision:
    """
    Score corridor hospitals using ETA + CoERS Trauma Priority Level (TPL) capabilities.
    Heavily penalizes facilities lacking 24/7 CT scan or open ICU beds for CRITICAL trauma
    to prevent fatal secondary inter-hospital transfers.
    """
    candidates = override_candidates if override_candidates is not None else load_corridor_hospitals(request.corridor_id)
    is_critical = vitals.iss_risk_tier == "CRITICAL"
    neuro_required = _needs_neurosurgery(vitals)
    any_corridor_neuro = any(
        c.has_neurosurgery and c.has_ct_scan and c.icu_beds_available > 0
        for c in candidates
    )

    evaluated: list[HospitalCandidate] = []
    for hosp in candidates:
        tpl_base = TPL_BASE_SCORES.get(hosp.tpl_level, 15.0)
        eta_component = float(np.clip(28.0 - hosp.eta_minutes * 0.85, 2.0, 28.0))

        capability_weights = np.array(
            [
                14.0 if hosp.has_ct_scan else 0.0,
                8.0 if hosp.has_blood_bank else 0.0,
                (14.0 if neuro_required else 8.0) if hosp.has_neurosurgery else 0.0,
                float(np.clip(hosp.icu_beds_available * 1.8, 0.0, 12.0)),
            ],
            dtype=float,
        )
        capability_component = float(np.sum(capability_weights))

        penalty = 0.0
        status = "STANDBY"
        rejection_reason: Optional[str] = None
        selection_rationale: Optional[str] = None

        if is_critical:
            missing_critical: list[str] = []
            if not hosp.has_ct_scan:
                missing_critical.append("no 24/7 CT scan")
                penalty += 42.0
            if hosp.icu_beds_available <= 0:
                missing_critical.append("0 open Trauma ICU beds")
                penalty += 38.0
            if not hosp.has_blood_bank:
                missing_critical.append("no blood bank")
                penalty += 15.0

            if not hosp.has_ct_scan or hosp.icu_beds_available <= 0:
                status = "REJECTED"
                missing_summary = ", ".join(missing_critical)
                rejection_reason = (
                    f"High secondary transfer risk for CRITICAL trauma ({vitals.iss_risk_tier}, "
                    f"ISS ~{vitals.estimated_iss_score}): {hosp.name} ({hosp.tpl_level}) has "
                    f"{missing_summary}. Despite {hosp.eta_minutes:.0f} min ETA, admitting here "
                    "would force an unsafe inter-hospital secondary transfer and forfeit Golden Hour survival."
                )
            elif neuro_required and not hosp.has_neurosurgery and any_corridor_neuro:
                penalty += 14.0
                selection_rationale = (
                    f"Secondary backup ({hosp.tpl_level}): has 24/7 CT and "
                    f"{hosp.icu_beds_available} ICU beds, but lacks 24/7 Neurosurgery; "
                    "bypassed in favor of TPL-1 Apex Trauma to eliminate secondary neuro transfer."
                )

        raw_score = tpl_base + eta_component + capability_component - penalty
        routing_score = round(float(np.clip(raw_score, 0.0, 100.0)), 1)

        evaluated.append(
            hosp.model_copy(
                update={
                    "routing_score": routing_score,
                    "selected": False,
                    "status": status,
                    "rejection_reason": rejection_reason,
                    "selection_rationale": selection_rationale,
                }
            )
        )

    evaluated.sort(key=lambda h: (h.status != "REJECTED", h.routing_score, -h.eta_minutes), reverse=True)

    winner = evaluated[0]
    winner_rationale = (
        f"Optimal CoERS {winner.tpl_level} match (Score {winner.routing_score}/100, "
        f"ETA {winner.eta_minutes:.0f} min, {winner.distance_km:.1f} km): verified 24/7 CT scan, "
        f"{'Blood Bank, ' if winner.has_blood_bank else ''}"
        f"{'24/7 Neurosurgery, ' if winner.has_neurosurgery else ''}"
        f"and {winner.icu_beds_available} open Trauma ICU beds — eliminates secondary transfer delay."
    )
    evaluated[0] = winner.model_copy(
        update={
            "selected": True,
            "status": "SELECTED",
            "rejection_reason": None,
            "selection_rationale": winner_rationale,
        }
    )

    for idx in range(1, len(evaluated)):
        cand = evaluated[idx]
        if cand.status != "REJECTED" and not cand.selection_rationale:
            evaluated[idx] = cand.model_copy(
                update={
                    "selection_rationale": (
                        f"Standby diversion facility ({cand.tpl_level}, ETA {cand.eta_minutes:.0f} min, "
                        f"ICU beds: {cand.icu_beds_available})."
                    )
                }
            )

    selected_hospital = evaluated[0]
    extrication_dispatched, extrication_reason = _evaluate_extrication(request)
    er_prep_checklist = _build_er_prep_checklist(
        request=request,
        vitals=vitals,
        selected_hospital=selected_hospital,
        extrication_dispatched=extrication_dispatched,
    )

    # Door-to-CT projection: ambulance ETA + pre-cleared CT gantry transfer (~6 min when pre-alerted)
    projected_door_to_ct_mins = round(selected_hospital.eta_minutes + (8.0 if extrication_dispatched else 6.0), 1)

    return TPLRoutingDecision(
        selected_hospital=selected_hospital,
        hospital_candidates=evaluated,
        extrication_unit_dispatched=extrication_dispatched,
        extrication_reason=extrication_reason,
        er_prep_checklist=er_prep_checklist,
        projected_door_to_ct_mins=projected_door_to_ct_mins,
    )
