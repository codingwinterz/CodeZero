from __future__ import annotations

import json
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

from app.config import max_bypass_minutes
from app.models.schemas import (
    CrashTriggerRequest,
    DecisionReason,
    ERPrepChecklistItem,
    HospitalCandidate,
    ParamedicVitals,
    Recommendation,
)

HOSPITALS_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "hospitals_tpl.json"

# Minutes of drive time a TPL-1 centre is worth when hospitals are otherwise equal. Our choice, kept small so
# it only breaks near ties.
TPL1_BONUS_MIN = 3.0

# A patient's possible needs: reason code, what it is called, and the message when a hospital lacks it.
CAPABILITIES: dict[str, tuple[str, str, str]] = {
    "ct": ("NO_CT", "a CT scan", "No CT scan."),
    "icu": ("NO_ICU_BED", "an open ICU bed", "No open ICU bed."),
    "neurosurgery": ("NO_NEUROSURGERY", "neurosurgery", "No neurosurgery, and this patient may need it."),
    "blood_bank": ("NO_BLOOD_BANK", "a blood bank", "No blood bank, and this patient may need blood."),
}


@dataclass
class TPLRoutingDecision:
    selected_hospital: Optional[HospitalCandidate]
    hospital_candidates: list[HospitalCandidate]
    extrication_unit_dispatched: bool
    extrication_reason: Optional[str]
    er_prep_checklist: list[ERPrepChecklistItem]
    projected_door_to_ct_mins: Optional[float]
    recommendation: Recommendation
    transfer_target: Optional[HospitalCandidate]
    decision_reasons: list[DecisionReason]
    max_bypass_minutes: float


@lru_cache(maxsize=1)
def _hospital_catalog() -> dict[str, list[dict]]:
    return json.loads(HOSPITALS_DATA_PATH.read_text(encoding="utf-8"))


def load_corridor_hospitals(corridor_id: str) -> list[HospitalCandidate]:
    """Load hospital candidates for a corridor from hospitals_tpl.json."""
    raw_catalog = _hospital_catalog()

    if corridor_id not in raw_catalog:
        available = ", ".join(sorted(raw_catalog.keys()))
        raise ValueError(f"Unsupported corridor_id '{corridor_id}'. Available: {available}")

    return [HospitalCandidate.model_validate(item) for item in raw_catalog[corridor_id]]


def required_capabilities(vitals: ParamedicVitals) -> list[str]:
    """
    What a hospital must have to receive this patient directly (keys of CAPABILITIES).

    Chest and cardiac cases need nothing extra: the hospital data has no cath lab or cardiac field.
    """
    injuries = " ".join(vitals.suspected_injuries).lower()
    needs = ["ct", "icu"]
    if vitals.consciousness_gcs <= 12 or any(word in injuries for word in ("head", "brain", "tbi", "spinal")):
        needs.append("neurosurgery")
    # Triage marks a systolic BP below 90 as SEVERE or CRITICAL_SUSPECTED bleeding.
    if vitals.bleeding_severity in ("SEVERE", "CRITICAL_SUSPECTED") or "hemorrhage" in injuries:
        needs.append("blood_bank")
    return needs


def _evaluate_extrication(request: CrashTriggerRequest, vitals: ParamedicVitals) -> Optional[DecisionReason]:
    """Send heavy rescue for a heavy truck or a reported entrapment. G-force alone is not enough."""
    vehicle = request.vehicle_type.lower()
    if "heavy" in vehicle and "truck" in vehicle:
        return DecisionReason(
            code="EXTRICATION_HEAVY_TRUCK",
            effect="INFO",
            message=f"Heavy truck collision ({request.peak_g_force:.1f}G): VEERA-type heavy rescue unit requested.",
        )
    if vitals.entrapment_reported:
        return DecisionReason(
            code="EXTRICATION_ENTRAPMENT_REPORTED",
            effect="INFO",
            message="Caller or paramedic reports someone trapped: VEERA-type heavy rescue unit requested.",
        )
    return None


def _build_er_prep_checklist(
    request: CrashTriggerRequest,
    vitals: ParamedicVitals,
    selected_hospital: HospitalCandidate,
    extrication_dispatched: bool,
    scene_eta_min: float,
) -> list[ERPrepChecklistItem]:
    """Generate a tailored 4-item hospital ER pre-arrival activation checklist."""
    eta_int = max(2, int(round(scene_eta_min + selected_hospital.eta_minutes)))
    injury_blob = " ".join(vitals.suspected_injuries).lower()

    # Item 1: trauma bay and CT
    if "brain" in injury_blob or "head" in injury_blob or vitals.consciousness_gcs <= 10:
        ct_protocol = "Head + Cervical Spine + Pan-Scan Trauma CT"
    elif "thoracic" in injury_blob or "pelvic" in injury_blob:
        ct_protocol = "Contrast Whole-Body Trauma CT (Thorax/Abdomen/Pelvis)"
    else:
        ct_protocol = "Rapid Polytrauma Pan-Scan CT + eFAST Ultrasound"

    item_1 = ERPrepChecklistItem(
        item_id="ER-CHK-01",
        category="Trauma Bay & Imaging",
        action=(
            f"Clear Red-Zone Trauma Bay 1 at {selected_hospital.name} and hold the CT scanner "
            f"for immediate {ct_protocol} on ambulance arrival (ETA {eta_int} min)."
        ),
        priority="STAT",
        assigned_unit="Emergency Medicine & Trauma Radiology",
        lead_time_minutes=max(2, eta_int - 4),
        status="DISPATCHED",
    )

    # Item 2: Blood Bank & Hemorrhage Control
    if not selected_hospital.has_blood_bank:
        blood_action = (
            "No blood bank listed here: prepare pressure control, IV access, warm fluids and TXA, "
            "and ask 108 to arrange blood."
        )
        blood_priority = "STAT"
    elif vitals.bleeding_severity in ("SEVERE", "CRITICAL_SUSPECTED"):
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
        assigned_unit="Blood Bank & Resuscitation Nursing",
        lead_time_minutes=max(3, eta_int - 3),
        status="DISPATCHED",
    )

    # Item 3: Specialty Surgical Team Activation
    teams: list[str] = []
    if "neurosurgery" in required_capabilities(vitals) and selected_hospital.has_neurosurgery:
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
            f"Pre-alert {', '.join(teams)} and reserve an ICU bed for "
            f"{vitals.iss_risk_tier}-tier admission (snapshot shows {selected_hospital.icu_beds_available} open, simulated)."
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
            f"open a radio link with the heavy rescue unit ({request.peak_g_force:.1f}G impact)."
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


def _transfer_item(transfer_target: Optional[HospitalCandidate], missing: list[str], eta: float) -> ERPrepChecklistItem:
    """Extra checklist item for a hospital that has CT and ICU but lacks something the patient needs."""
    destination = transfer_target.name if transfer_target else f"a hospital with {_name_needs(missing)}, confirmed by 108"
    return ERPrepChecklistItem(
        item_id="ER-CHK-05",
        category="Onward Transfer",
        action=f"This hospital lacks {_name_needs(missing)}. Alert 108 now and plan a transfer to {destination}.",
        priority="STAT",
        assigned_unit="108 Coordination",
        lead_time_minutes=max(1, round(eta) - 2),
        status="DISPATCHED",
    )


def _build_stabilise_checklist(
    vitals: ParamedicVitals,
    first_stop: HospitalCandidate,
    transfer_target: Optional[HospitalCandidate],
    scene_eta_min: float,
) -> list[ERPrepChecklistItem]:
    """Checklist for a nearest facility that lacks something this patient needs."""
    eta_int = max(2, int(round(scene_eta_min + first_stop.eta_minutes)))
    lead = max(1, eta_int - 2)
    destination = transfer_target.name if transfer_target else "a trauma centre confirmed by 108"
    rows = [
        ("Airway & Breathing", f"Prepare airway, suction and oxygen at {first_stop.name} (arrival in {eta_int} min).",
         "Duty Medical Officer"),
        ("Bleeding Control", "Prepare pressure dressings, tourniquet, IV access and fluids.", "Emergency Nursing"),
        ("Onward Transfer", f"Keep an ambulance ready for onward transfer to {destination} once stabilised.",
         "108 Coordination"),
        ("Pre-Alert", f"Send GCS {vitals.consciousness_gcs}, BP and suspected injuries ahead to {destination}.",
         "Duty Medical Officer"),
    ]
    return [
        ERPrepChecklistItem(
            item_id=f"ER-CHK-{i:02d}",
            category=category,
            action=action,
            priority="STAT",
            assigned_unit=unit,
            lead_time_minutes=lead,
        )
        for i, (category, action, unit) in enumerate(rows, start=1)
    ]


def is_unverified(h: HospitalCandidate) -> bool:
    return h.tpl_level == "Unverified" or h.capability_source == "UNVERIFIED"


def is_trauma_capable(h: HospitalCandidate) -> bool:
    """Known tier, CT and at least one open ICU bed. Each patient may need more: see required_capabilities."""
    return not is_unverified(h) and h.has_ct_scan is True and (h.icu_beds_available or 0) > 0


def _missing(h: HospitalCandidate, needs: list[str]) -> list[str]:
    """Needs this hospital does not meet. An unknown value counts as missing."""
    has = {
        "ct": h.has_ct_scan is True,
        "icu": (h.icu_beds_available or 0) > 0,
        "neurosurgery": h.has_neurosurgery is True,
        "blood_bank": h.has_blood_bank is True,
    }
    return [n for n in needs if not has[n]]


def _meets_needs(h: HospitalCandidate, needs: list[str]) -> bool:
    return not is_unverified(h) and not _missing(h, needs)


def _name_needs(needs: list[str]) -> str:
    names = [CAPABILITIES[n][1] for n in needs]
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _tier_bonus(h: HospitalCandidate) -> float:
    return TPL1_BONUS_MIN if h.tpl_level.startswith("TPL-1") else 0.0


def _score_candidate(hosp: HospitalCandidate, vitals: ParamedicVitals, needs: list[str]) -> HospitalCandidate:
    """Rule out hospitals that lack something the patient needs. Score the rest: one point is one minute."""
    if is_unverified(hosp):
        unknown = DecisionReason(
            code="CAPABILITY_UNVERIFIED",
            effect="REJECT",
            message="CT, ICU, blood bank and neurosurgery are unknown for this facility, so it is not scored.",
        )
        return hosp.model_copy(
            update={
                "routing_score": 0.0,
                "score_components": {},
                "reasons": [unknown],
                "selected": False,
                "status": "UNVERIFIED",
                "rejection_reason": None,
                "selection_rationale": unknown.message,
            }
        )

    reasons = [
        DecisionReason(code=CAPABILITIES[n][0], effect="REJECT", message=CAPABILITIES[n][2])
        for n in _missing(hosp, needs)
    ]
    components = {} if reasons else {"eta": round(max(0.0, 100.0 - hosp.eta_minutes), 1), "tier": _tier_bonus(hosp)}
    return hosp.model_copy(
        update={
            "routing_score": round(sum(components.values()), 1),
            "score_components": components,
            "reasons": reasons,
            "selected": False,
            "status": "REJECTED" if reasons else "STANDBY",
            "rejection_reason": (
                f"{' '.join(r.message for r in reasons)} A {vitals.iss_risk_tier} patient "
                f"(est. ISS ~{vitals.estimated_iss_score}) taken here may need a second transfer, "
                f"despite the {hosp.eta_minutes:.0f} min drive."
                if reasons
                else None
            ),
            "selection_rationale": None,
        }
    )


def _mark(h: HospitalCandidate, status: str, reason: DecisionReason) -> HospitalCandidate:
    """Give a candidate its final role in the decision."""
    return h.model_copy(
        update={
            "status": status,
            "selected": status in ("SELECTED", "STABILISE_FIRST"),
            "rejection_reason": None,
            "selection_rationale": reason.message,
            "reasons": [reason, *h.reasons],
        }
    )


def _as_transfer_target(h: HospitalCandidate) -> HospitalCandidate:
    return _mark(
        h,
        "TRANSFER_TARGET",
        DecisionReason(code="TRANSFER_TARGET", effect="INFO", message="Best capable hospital for onward transfer."),
    )


def _why_first(winner: HospitalCandidate, within: list[HospitalCandidate]) -> str:
    closest = min(within, key=lambda h: h.eta_minutes)
    if winner.eta_minutes <= closest.eta_minutes:
        return "the shortest drive of those that do"
    return (
        f"a drive {winner.eta_minutes - closest.eta_minutes:.1f} min longer than {closest.name}, allowed because it is "
        f"TPL-1 (up to {TPL1_BONUS_MIN:g} min)"
    )


def _outcome(d: TPLRoutingDecision) -> str:
    if d.selected_hospital is None:
        return "no hospital would qualify and the answer would be to call 108"
    if d.recommendation == "DIRECT_TO_TRAUMA_CENTRE":
        return f"{d.selected_hospital.name} would be chosen"
    return f"the patient would be stabilised at {d.selected_hospital.name} first"


def _what_would_change(
    h: HospitalCandidate,
    decision: TPLRoutingDecision,
    vitals: ParamedicVitals,
    rerun: Callable[[ParamedicVitals, list[HospitalCandidate]], TPLRoutingDecision],
) -> str:
    """Re-run the router with one fact changed, so the explanation always matches the real rules."""
    chosen = decision.selected_hospital
    others = decision.hospital_candidates

    def with_change(**update) -> TPLRoutingDecision:
        return rerun(vitals, [c.model_copy(update=update) if c.hospital_id == h.hospital_id else c for c in others])

    if vitals.airway_cardiac_emergency and chosen:
        normal = rerun(vitals.model_copy(update={"airway_cardiac_emergency": False}), others)
        if h.selected:
            same = normal.recommendation == "DIRECT_TO_TRAUMA_CENTRE" and normal.selected_hospital.hospital_id == h.hospital_id
            if same:
                return "Nothing: it is also the best choice without the airway or cardiac emergency."
            return f"If the patient were breathing with a pulse, {_outcome(normal)}."
        return f"The nearest facility goes first in an airway or cardiac emergency; {chosen.name} is closer."
    if is_unverified(h):
        return "It would be scored if its trauma level, CT and ICU status were confirmed."
    if h.status == "SELECTED":
        return f"If its last ICU bed were taken, {_outcome(with_change(icu_beds_available=0))}."
    if h.status == "STABILISE_FIRST" and decision.transfer_target:
        extra = decision.transfer_target.eta_minutes - min(c.eta_minutes for c in others)
        return f"With a bypass limit of {extra:.0f} min or more, {decision.transfer_target.name} would be chosen directly."
    missing = _missing(h, required_capabilities(vitals))
    if h.selected:
        return f"If it had {_name_needs(missing)}, no transfer would be expected."
    if missing:
        full = {"ct": {"has_ct_scan": True}, "icu": {"icu_beds_available": 1},
                "neurosurgery": {"has_neurosurgery": True}, "blood_bank": {"has_blood_bank": True}}
        fixed = with_change(**{field: value for n in missing for field, value in full[n].items()})
        if fixed.selected_hospital and fixed.selected_hospital.hospital_id == h.hospital_id:
            return f"It would be chosen if it had {_name_needs(missing)}."
        return f"Even with {_name_needs(missing)}, {_outcome(fixed)}."
    too_far = next((r for r in h.reasons if r.code == "BEYOND_BYPASS_LIMIT"), None)
    if too_far:
        extra = h.eta_minutes - min(c.eta_minutes for c in others)
        return f"It is {extra:.0f} min past the nearest facility; it would be considered at {decision.max_bypass_minutes:g} min or less."
    gap = (h.eta_minutes - _tier_bonus(h)) - (chosen.eta_minutes - _tier_bonus(chosen)) if chosen else 0.0
    if gap <= 0:
        return f"It ties with {chosen.name}, which is closer." if chosen else "No change identified."
    return f"It would overtake {chosen.name} if its drive were more than {round(gap, 1):g} min shorter."


_STATUS_ORDER = {"SELECTED": 0, "STABILISE_FIRST": 0, "TRANSFER_TARGET": 1, "STANDBY": 2, "REJECTED": 3, "UNVERIFIED": 4}


def _decide(
    request: CrashTriggerRequest,
    vitals: ParamedicVitals,
    candidates: list[HospitalCandidate],
    scene_eta_min: float,
) -> TPLRoutingDecision:
    """
    Choose where the ambulance goes first.

    Work out what the patient needs, then take the first rung that applies. "Within the limit" means at most
    the max bypass time past the nearest facility.

    1. Hospitals with everything needed, within the limit: shortest drive, with a small bonus for TPL-1.
    2. Hospitals with CT and an open ICU bed, within the limit: the nearest, flagged with what it is missing.
    3. Otherwise stabilise at the nearest facility and transfer to the best hospital with everything needed.
       If there is no such hospital, nothing is selected and the answer is "call 108".

    No breathing, no pulse or choking overrides all of this: go to the nearest facility.

    scene_eta_min (ambulance to crash) is the same for every hospital, so it shifts arrival times
    but never affects the choice.
    """
    needs = required_capabilities(vitals)
    limit = max_bypass_minutes()

    scored = {c.hospital_id: _score_candidate(c, vitals, needs) for c in candidates}
    nearest = min(scored.values(), key=lambda h: h.eta_minutes, default=None)
    capable = sorted(
        (h for h in scored.values() if _meets_needs(h, needs)),
        key=lambda h: (h.eta_minutes - _tier_bonus(h), h.eta_minutes),
    )
    within = [h for h in capable if h.eta_minutes - nearest.eta_minutes <= limit]
    partial = min(
        (h for h in scored.values() if is_trauma_capable(h) and h.eta_minutes - nearest.eta_minutes <= limit),
        key=lambda h: (h.eta_minutes, len(_missing(h, needs))),
        default=None,
    )

    decision_reasons: list[DecisionReason] = []
    transfer_target: Optional[HospitalCandidate] = None
    for h in capable:
        if h not in within:
            too_far = DecisionReason(
                code="BEYOND_BYPASS_LIMIT",
                effect="REJECT",
                message=(
                    f"{h.eta_minutes - nearest.eta_minutes:.0f} min beyond the nearest facility "
                    f"(limit {limit:g} min)."
                ),
            )
            scored[h.hospital_id] = h.model_copy(
                update={"reasons": [too_far, *h.reasons], "selection_rationale": too_far.message}
            )

    no_capable = DecisionReason(
        code="NO_CAPABLE_FACILITY",
        effect="INFO",
        message="No verified trauma-capable facility found, call 108.",
    )
    first_stop: Optional[HospitalCandidate] = None
    if vitals.airway_cardiac_emergency and nearest is not None:
        recommendation: Recommendation = "STABILISE_FIRST"
        reason = DecisionReason(
            code="AIRWAY_CARDIAC_EMERGENCY",
            effect="SELECT",
            message=(
                f"Stabilise first: {', '.join(vitals.airway_evidence) or 'airway/cardiac emergency'}. "
                f"Going to the nearest facility ({nearest.name}, {nearest.eta_minutes:.0f} min) regardless of score."
            ),
        )
        first_stop = _mark(nearest, "STABILISE_FIRST", reason)
        if capable and not _meets_needs(nearest, needs):
            transfer_target = _as_transfer_target(scored[(within or capable)[0].hospital_id])
    elif within:
        recommendation = "DIRECT_TO_TRAUMA_CENTRE"
        winner = within[0]
        extra = winner.eta_minutes - nearest.eta_minutes
        reason = DecisionReason(
            code="BEST_CAPABLE_WITHIN_LIMIT",
            effect="SELECT",
            message=(
                f"Has what this patient needs, with {_why_first(winner, within)}. CT available per hospital data (preset demo data), "
                f"{winner.icu_beds_available} ICU beds in the simulated snapshot; "
                f"{extra:.0f} min beyond the nearest facility (limit {limit:g} min)."
            ),
        )
        first_stop = _mark(winner, "SELECTED", reason)
    elif partial:
        recommendation = "STABILISE_THEN_TRANSFER"
        reason = DecisionReason(
            code="PARTIAL_MATCH_WITHIN_LIMIT",
            effect="SELECT",
            message=(
                f"Missing: {_name_needs(_missing(partial, needs))}. Expect a secondary transfer; alert the receiving ER "
                f"and 108. Nearest hospital with CT and an open ICU bed ({partial.eta_minutes:.0f} min); none within the "
                f"{limit:g} min limit has everything this patient needs."
            ),
        )
        first_stop = _mark(partial, "STABILISE_FIRST", reason)
        if capable:
            transfer_target = _as_transfer_target(scored[capable[0].hospital_id])
    elif not capable:
        recommendation = "NO_CAPABLE_FACILITY"
        reason = no_capable
    else:
        recommendation = "STABILISE_THEN_TRANSFER"
        best = scored[capable[0].hospital_id]
        extra = best.eta_minutes - nearest.eta_minutes
        reason = DecisionReason(
            code="MAX_BYPASS_EXCEEDED",
            effect="SELECT",
            message=(
                f"Stabilise at nearest facility first, then transfer: {best.name} is {extra:.0f} min further "
                f"than {nearest.name}, over the {limit:g} min bypass limit."
            ),
        )
        first_stop = _mark(nearest, "STABILISE_FIRST", reason)
        transfer_target = _as_transfer_target(best)
    decision_reasons.append(reason)
    decision_reasons.append(
        DecisionReason(
            code="REQUIRED_CAPABILITIES", effect="INFO", message=f"This patient needs {_name_needs(needs)}."
        )
    )
    if not capable and reason.code == "AIRWAY_CARDIAC_EMERGENCY":
        decision_reasons.append(no_capable)
    if transfer_target:
        scored[transfer_target.hospital_id] = transfer_target
    if first_stop:
        scored[first_stop.hospital_id] = first_stop

    evaluated = sorted(
        scored.values(),
        key=lambda h: (_STATUS_ORDER[h.status], not is_trauma_capable(h), -h.routing_score, h.eta_minutes),
    )
    for i, h in enumerate(evaluated):
        if h.status == "STANDBY" and not h.selection_rationale:
            standby = DecisionReason(
                code="LOWER_PRIORITY",
                effect="INFO",
                message=f"Has what this patient needs, but {h.eta_minutes:.0f} min away.",
            )
            evaluated[i] = h.model_copy(
                update={"selection_rationale": standby.message, "reasons": [*h.reasons, standby]}
            )

    extrication = _evaluate_extrication(request, vitals)
    extrication_dispatched = extrication is not None
    if extrication:
        decision_reasons.append(extrication)
    if first_stop is None:
        checklist, door_to_ct = [], None
    elif _meets_needs(first_stop, needs) or reason.code == "PARTIAL_MATCH_WITHIN_LIMIT":
        checklist = _build_er_prep_checklist(
            request=request,
            vitals=vitals,
            selected_hospital=first_stop,
            extrication_dispatched=extrication_dispatched,
            scene_eta_min=scene_eta_min,
        )
        if reason.code == "PARTIAL_MATCH_WITHIN_LIMIT":
            arrival = scene_eta_min + first_stop.eta_minutes
            checklist.append(_transfer_item(transfer_target, _missing(first_stop, needs), arrival))
        # Assumed 6 min from door to scanner with a pre-alerted CT, 8 after extrication.
        door_to_ct = round(scene_eta_min + first_stop.eta_minutes + (8.0 if extrication_dispatched else 6.0), 1)
    else:
        checklist = _build_stabilise_checklist(vitals, first_stop, transfer_target, scene_eta_min)
        door_to_ct = None

    return TPLRoutingDecision(
        selected_hospital=first_stop,
        hospital_candidates=evaluated,
        extrication_unit_dispatched=extrication_dispatched,
        extrication_reason=extrication.message if extrication else None,
        er_prep_checklist=checklist,
        projected_door_to_ct_mins=door_to_ct,
        recommendation=recommendation,
        transfer_target=transfer_target,
        decision_reasons=decision_reasons,
        max_bypass_minutes=limit,
    )


def route_to_tpl_hospital(
    request: CrashTriggerRequest,
    vitals: ParamedicVitals,
    override_candidates: Optional[list[HospitalCandidate]] = None,
    scene_eta_min: float = 0.0,
) -> TPLRoutingDecision:
    """Route the patient (see _decide for the rules) and explain what would change the result."""
    candidates = override_candidates if override_candidates is not None else load_corridor_hospitals(request.corridor_id)
    decision = _decide(request, vitals, candidates, scene_eta_min)

    def rerun(v: ParamedicVitals, c: list[HospitalCandidate]) -> TPLRoutingDecision:
        return _decide(request, v, c, scene_eta_min)

    explained = [
        h.model_copy(update={"what_would_change": _what_would_change(h, decision, vitals, rerun)})
        for h in decision.hospital_candidates
    ]
    by_id = {h.hospital_id: h for h in explained}
    return replace(
        decision,
        hospital_candidates=explained,
        selected_hospital=by_id[decision.selected_hospital.hospital_id] if decision.selected_hospital else None,
        transfer_target=by_id[decision.transfer_target.hospital_id] if decision.transfer_target else None,
    )
