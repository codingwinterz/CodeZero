from __future__ import annotations

import re
from typing import Optional

import numpy as np

from app.engines.clinical_text import find_airway_emergency, strip_negated_findings
from app.models.schemas import (
    BleedingSeverity,
    CrashTriggerRequest,
    ISSRiskTier,
    ParamedicVitals,
)

SPEECH_CLARITY_THRESHOLD = 0.35
FALLBACK_EXTRACTION_CONFIDENCE = 0.54
AIRWAY_MAX_GCS = 8
ENTRAPMENT_INJURY = "Vehicle Cabin / Steering Column Entrapment"
AIRWAY_MIN_ISS = 25


def _is_airway_icon(icon: str) -> bool:
    low = icon.lower()
    return any(token in low for token in ("cardiac", "breath", "chok"))


def _airway_evidence(request: CrashTriggerRequest) -> list[str]:
    """Collect airway/cardiac evidence from transcripts and icons, whatever the audio quality."""
    text = " | ".join(p for p in (request.paramedic_transcript, request.caller_transcript) if p)
    icons = [f"icon: {ic.strip()}" for ic in request.visual_triage_icons if _is_airway_icon(ic)]
    return find_airway_emergency(text) + icons


def _compute_kinematic_index(request: CrashTriggerRequest) -> float:
    """Compute a normalized [0.0, 1.0] trauma severity index from crash kinematics."""
    g_component = float(np.clip((request.peak_g_force - 2.0) / 8.0, 0.0, 1.0))
    rollover_component = 0.22 if request.rollover_detected else 0.0
    vtype = request.vehicle_type.lower()
    if any(token in vtype for token in ("two-wheeler", "motorcycle", "bike", "truck", "heavy")):
        vehicle_component = 0.24
    else:
        vehicle_component = 0.10
    return float(np.clip(g_component + rollover_component + vehicle_component, 0.0, 1.0))


def _kinematic_fallback_triage(request: CrashTriggerRequest) -> ParamedicVitals:
    """
    Safe kinematic G-force inference fallback when speech-band (300-3400 Hz) clarity
    falls below 35%. Recommends 1-Tap Visual Emergency Icons instead of guessing from noisy audio.
    """
    kinematic_index = _compute_kinematic_index(request)
    vtype = request.vehicle_type.lower()

    suspected_injuries: list[str] = []
    if "two-wheeler" in vtype or "bike" in vtype or "motorcycle" in vtype:
        suspected_injuries.append("Suspected Traumatic Brain Injury (High-G Two-Wheeler Ejection)")
        if request.rollover_detected:
            suspected_injuries.append("Suspected Cervical Spine & Thoracic Blunt Trauma (Rollover)")
        suspected_injuries.append("Suspected Long-Bone Fracture & Internal Hemorrhage")
    elif "truck" in vtype or "heavy" in vtype:
        suspected_injuries.append("Suspected Heavy Cabin Crush / Thoracic Entrapment Trauma")
        suspected_injuries.append("Suspected Pelvic Fracture & Internal Hemorrhage")
    else:
        suspected_injuries.append("Suspected High-Energy Blunt Polytrauma (Kinematic Inference)")
        if request.rollover_detected:
            suspected_injuries.append("Suspected Head & Spinal Rollover Trauma")

    if request.peak_g_force >= 6.5 or kinematic_index >= 0.72:
        iss_risk_tier: ISSRiskTier = "CRITICAL"
        estimated_iss_score = int(np.clip(round(19 + kinematic_index * 19), 19, 45))
        consciousness_gcs = 9
        bleeding_severity: BleedingSeverity = "CRITICAL_SUSPECTED"
    elif request.peak_g_force >= 4.5 or kinematic_index >= 0.48:
        iss_risk_tier = "HIGH"
        estimated_iss_score = int(np.clip(round(13 + kinematic_index * 14), 13, 24))
        consciousness_gcs = 12
        bleeding_severity = "MODERATE"
    else:
        iss_risk_tier = "MODERATE"
        estimated_iss_score = 9
        consciousness_gcs = 14
        bleeding_severity = "MODERATE"

    airway = _airway_evidence(request)
    if airway:
        iss_risk_tier = "CRITICAL"
        estimated_iss_score = max(estimated_iss_score, AIRWAY_MIN_ISS)
        consciousness_gcs = min(consciousness_gcs, AIRWAY_MAX_GCS)
        suspected_injuries.insert(0, "Airway / Breathing or Cardiac Emergency")

    clarity_pct = int(round(request.speech_clarity_ratio * 100))
    fallback_reason = (
        f"Speech-band (300-3400 Hz) clarity ({clarity_pct}%) fell below the "
        f"{int(SPEECH_CLARITY_THRESHOLD * 100)}% voice reliability threshold. Suppressed "
        f"noisy voice extraction, recommended 1-Tap Visual Emergency Icons, and triggered "
        f"conservative kinematic G-force inference ({request.peak_g_force:.1f}G, {request.vehicle_type}, "
        f"rollover={'Yes' if request.rollover_detected else 'No'})."
    )

    translated_summary = (
        f"[DUAL-MODE FALLBACK — SPEECH CLARITY {clarity_pct}%] "
        f"Low highway voice clarity; inferred {iss_risk_tier} trauma risk from "
        f"{request.peak_g_force:.1f}G {request.vehicle_type} impact"
        f"{' with rollover' if request.rollover_detected else ''}. "
        f"Switch to 1-Tap Visual Emergency Icons or proceed with Apex Trauma precautions."
    )

    return ParamedicVitals(
        consciousness_gcs=consciousness_gcs,
        estimated_age_sex="Unknown (Low Speech Clarity — Use 1-Tap Visual Icons)",
        blood_pressure="Unverified — Hemorrhagic Shock Precaution Active",
        suspected_injuries=suspected_injuries,
        bleeding_severity=bleeding_severity,
        iss_risk_tier=iss_risk_tier,
        estimated_iss_score=estimated_iss_score,
        speech_clarity_ratio=request.speech_clarity_ratio,
        visual_triage_icons=list(request.visual_triage_icons),
        extraction_confidence=FALLBACK_EXTRACTION_CONFIDENCE,
        fallback_triggered=True,
        fallback_reason=fallback_reason,
        airway_cardiac_emergency=bool(airway),
        airway_evidence=airway,
        triage_source="Low Speech-Band Clarity -> 1-Tap Visual Icons + Kinematic Fallback",
        caller_language=request.caller_language,
        translated_summary=translated_summary,
    )


def _extract_gcs(combined_text: str, request: CrashTriggerRequest) -> int:
    match = re.search(r"\bGCS\s*[:=]?\s*(\d{1,2})\b", combined_text, flags=re.IGNORECASE)
    if match:
        return int(np.clip(int(match.group(1)), 3, 15))

    lowered = combined_text.lower()
    unconscious_markers = (
        "unconscious",
        "unresponsive",
        "not responding",
        "not conscious",
        "isn't conscious",
        "lost consciousness",
        "coma",
        "மயக்க",
        "ଅଚେତ",
        "बेहोश",
    )
    if any(marker in lowered for marker in unconscious_markers):
        return 8

    if request.peak_g_force >= 8.5:
        return 9
    if request.peak_g_force >= 6.5:
        return 11
    return 14


def _extract_age_sex(combined_text: str) -> str:
    # Pattern 1: "Male ~28" or "Female 34"
    match = re.search(
        r"\b(Male|Female)\s*(~?\s*\d{1,2})\b",
        combined_text,
        flags=re.IGNORECASE,
    )
    if match:
        sex = match.group(1).capitalize()
        age_str = re.sub(r"\s+", "", match.group(2))
        return f"{sex} {age_str}"

    # Pattern 2: "28yo Male" or "34M"
    match_alt = re.search(
        r"\b(~?\d{1,2})\s*(?:yo|y/o|yrs?|years?)?\s*(Male|Female|M|F)\b",
        combined_text,
        flags=re.IGNORECASE,
    )
    if match_alt:
        age_str = match_alt.group(1)
        raw_sex = match_alt.group(2).upper()
        sex = "Male" if raw_sex.startswith("M") else "Female"
        return f"{sex} {age_str}"

    if "driver" in combined_text.lower() or "ଡ୍ରାଇଭର" in combined_text:
        return "Adult Driver (Age Unspecified)"
    return "Adult Victim (Age/Sex Pending EMS Confirmation)"


def _extract_bp(combined_text: str) -> tuple[str, Optional[int]]:
    match = re.search(
        r"\bBP\s*[:=]?\s*(\d{2,3})\s*/\s*(\d{2,3})\b",
        combined_text,
        flags=re.IGNORECASE,
    )
    if match:
        systolic = int(match.group(1))
        diastolic = int(match.group(2))
        return f"{systolic}/{diastolic} mmHg", systolic
    return "Pending Cuff Reading (Telemetry Shock Watch)", None


def _extract_injuries(combined_text: str, request: CrashTriggerRequest) -> list[str]:
    lowered = combined_text.lower()
    injuries: list[str] = []

    injury_rules: list[tuple[tuple[str, ...], str]] = [
        (
            ("head bleed", "head injury", "tbi", "skull", "intracranial", "தலையில்"),
            "Severe Head Bleed / Suspected Traumatic Brain Injury (TBI)",
        ),
        (
            ("femur fracture", "femur", "thigh fracture"),
            "Suspected Femur Fracture",
        ),
        (
            ("pelvic fracture", "pelvis", "hip crush"),
            "Suspected Pelvic Fracture",
        ),
        (
            ("thoracic crush", "chest crush", "chest trauma", "rib fracture", "ଛାତିରେ"),
            "Suspected Thoracic Crush Injury",
        ),
        (
            ("entrapment", "trapped", "pinned", "steering column", "ଫସି"),
            ENTRAPMENT_INJURY,
        ),
        (
            ("spinal", "cervical", "neck injury", "spine"),
            "Suspected Cervical / Spinal Cord Trauma",
        ),
        (
            ("internal bleed", "abdominal", "spleen", "liver laceration"),
            "Suspected Internal Hemorrhage",
        ),
    ]

    for keywords, label in injury_rules:
        if any(kw in lowered for kw in keywords):
            injuries.append(label)

    if not injuries:
        if request.rollover_detected:
            injuries.append("Suspected Rollover Polytrauma (Mechanism-Based)")
        else:
            injuries.append(f"Suspected Blunt Trauma ({request.vehicle_type} Impact)")

    return injuries


def _classify_bleeding(combined_text: str, systolic_bp: Optional[int]) -> BleedingSeverity:
    lowered = combined_text.lower()
    severe_markers = (
        "severe head bleed",
        "severe bleed",
        "severe bleeding",
        "massive bleed",
        "arterial",
        "uncontrolled hemorrhage",
        "பலத்த ரத்தம்",
        "ପ୍ରବଳ ରକ୍ତସ୍ରାବ",
    )
    if any(m in lowered for m in severe_markers):
        return "SEVERE"

    moderate_markers = ("bleed", "bleeding", "blood", "hemorrhage", "ரத்தம்", "ରକ୍ତ")
    if any(m in lowered for m in moderate_markers):
        if systolic_bp is not None and systolic_bp < 90:
            return "SEVERE"
        return "MODERATE"

    if systolic_bp is not None and systolic_bp < 90:
        return "CRITICAL_SUSPECTED"
    return "NONE"


def _build_translated_summary(
    request: CrashTriggerRequest,
    age_sex: str,
    gcs: int,
    bp: str,
    bleeding: BleedingSeverity,
    injuries: list[str],
    iss_risk_tier: ISSRiskTier,
) -> str:
    injury_str = "; ".join(injuries)
    return (
        f"[{request.caller_language} Caller + EMS Fusion] {age_sex}, GCS {gcs}, BP {bp}, "
        f"Bleeding: {bleeding}, ISS Risk: {iss_risk_tier}. "
        f"Clinical findings: {injury_str}."
    )


def _visual_icons_triage(request: CrashTriggerRequest) -> ParamedicVitals:
    """Deterministic clinical triage from 1-Tap Visual Emergency Icons (loud highway mode)."""
    icons = [ic.strip() for ic in request.visual_triage_icons if ic.strip()]
    lower_icons = {ic.lower() for ic in icons}
    kinematic_index = _compute_kinematic_index(request)

    injuries: list[str] = []
    gcs = 13
    bleeding: BleedingSeverity = "MODERATE"
    bp = "Pending EMS cuff (Visual Icon Triage)"

    if any("trauma" in ic or "bleed" in ic for ic in lower_icons):
        injuries.append("Active Severe Trauma / Hemorrhage (1-Tap Visual Icon)")
        bleeding = "SEVERE"
        bp = "Shock Precaution Active (Visual Triage)"
    if any("unconscious" in ic for ic in lower_icons):
        injuries.append("Unconscious / Suspected Traumatic Brain Injury (1-Tap Visual Icon)")
        gcs = 7
    if any("multi" in ic or "vehicle" in ic for ic in lower_icons):
        injuries.append("Multi-Vehicle Collision / Entrapment Risk (1-Tap Visual Icon)")
    airway = _airway_evidence(request)
    if airway:
        injuries.insert(0, "Airway / Breathing or Cardiac Emergency")
        gcs = min(gcs, AIRWAY_MAX_GCS)
    if not injuries:
        injuries.append("Blunt Highway Trauma (1-Tap Visual Triage)")

    is_critical = (
        gcs <= 8
        or bleeding == "SEVERE"
        or len(icons) >= 2
        or request.peak_g_force >= 6.5
    )
    iss_risk_tier: ISSRiskTier = "CRITICAL" if is_critical else "HIGH"
    estimated_iss_score = int(np.clip(round(22 + len(icons) * 6 + kinematic_index * 12), 16, 52))

    return ParamedicVitals(
        consciousness_gcs=gcs,
        estimated_age_sex="Adult Responder-Reported (1-Tap Visual Triage)",
        blood_pressure=bp,
        suspected_injuries=injuries,
        bleeding_severity=bleeding,
        iss_risk_tier=iss_risk_tier,
        estimated_iss_score=estimated_iss_score,
        speech_clarity_ratio=request.speech_clarity_ratio,
        visual_triage_icons=icons,
        extraction_confidence=0.94,
        fallback_triggered=False,
        fallback_reason=None,
        airway_cardiac_emergency=bool(airway),
        airway_evidence=airway,
        triage_source="Dual-Mode 1-Tap Visual Emergency Icons + Kinematic Fusion",
        caller_language=request.caller_language,
        translated_summary=(
            f"[1-TAP VISUAL TRIAGE] Icons: {', '.join(icons)} | GCS {gcs} | "
            f"Bleeding: {bleeding} | ISS Risk: {iss_risk_tier}."
        ),
    )


def extract_paramedic_vitals(request: CrashTriggerRequest) -> ParamedicVitals:
    """
    Extract structured clinical vitals via Dual-Mode Highway Triage:
    - If 1-Tap Visual Emergency Icons are provided, use deterministic visual triage.
    - If speech-band (300-3400 Hz) clarity < 35%, suppress noisy ASR and switch to
      1-Tap Visual Icon suggestion + kinematic G-force inference (confidence 0.54).
    """
    if request.visual_triage_icons:
        return _visual_icons_triage(request)

    if request.speech_clarity_ratio < SPEECH_CLARITY_THRESHOLD:
        return _kinematic_fallback_triage(request)

    combined_parts = [p.strip() for p in (request.paramedic_transcript or "", request.caller_transcript or "") if p.strip()]
    airway = _airway_evidence(request)
    combined_text = strip_negated_findings(" | ".join(combined_parts))

    gcs = _extract_gcs(combined_text, request)
    if airway:
        gcs = min(gcs, AIRWAY_MAX_GCS)
    age_sex = _extract_age_sex(combined_text)
    bp_str, systolic_bp = _extract_bp(combined_text)
    suspected_injuries = _extract_injuries(combined_text, request)
    if airway:
        suspected_injuries.insert(0, "Airway / Breathing or Cardiac Emergency")
    bleeding = _classify_bleeding(combined_text, systolic_bp)

    kinematic_index = _compute_kinematic_index(request)
    is_hypotensive = systolic_bp is not None and systolic_bp < 90
    is_heavy_truck = "truck" in request.vehicle_type.lower() or "heavy" in request.vehicle_type.lower()

    # Compute clinical + kinematic ISS risk tier & approximate ISS score
    score_components = np.array(
        [
            14.0 if gcs <= 8 else (8.0 if gcs <= 12 else 2.0),
            12.0 if is_hypotensive else 0.0,
            10.0 if bleeding in ("SEVERE", "CRITICAL_SUSPECTED") else (4.0 if bleeding == "MODERATE" else 0.0),
            float(min(len(suspected_injuries) * 4.5, 16.0)),
            kinematic_index * 10.0,
        ],
        dtype=float,
    )
    estimated_iss_score = int(np.clip(round(float(np.sum(score_components))), 4, 65))
    if airway:
        estimated_iss_score = max(estimated_iss_score, AIRWAY_MIN_ISS)

    if (
        gcs <= 8
        or is_hypotensive
        or bleeding == "SEVERE"
        or estimated_iss_score >= 25
        or (is_heavy_truck and request.peak_g_force >= 8.0)
    ):
        iss_risk_tier: ISSRiskTier = "CRITICAL"
    elif gcs <= 12 or estimated_iss_score >= 16 or request.peak_g_force >= 6.0:
        iss_risk_tier = "HIGH"
    elif estimated_iss_score >= 9 or request.peak_g_force >= 4.0:
        iss_risk_tier = "MODERATE"
    else:
        iss_risk_tier = "LOW"

    base_confidence = 0.96 if request.paramedic_transcript else 0.86
    clarity_penalty = float(np.clip((0.85 - request.speech_clarity_ratio) * 0.22, 0.0, 0.14))
    extraction_confidence = round(float(np.clip(base_confidence - clarity_penalty, 0.70, 0.98)), 2)

    triage_source = (
        f"Voice Triage ({request.caller_language} + Paramedic) + Kinematic Fusion"
        if request.paramedic_transcript
        else f"Multilingual Voice Triage ({request.caller_language}) + Kinematic Fusion"
    )

    translated_summary = _build_translated_summary(
        request=request,
        age_sex=age_sex,
        gcs=gcs,
        bp=bp_str,
        bleeding=bleeding,
        injuries=suspected_injuries,
        iss_risk_tier=iss_risk_tier,
    )

    return ParamedicVitals(
        consciousness_gcs=gcs,
        estimated_age_sex=age_sex,
        blood_pressure=bp_str,
        suspected_injuries=suspected_injuries,
        bleeding_severity=bleeding,
        iss_risk_tier=iss_risk_tier,
        estimated_iss_score=estimated_iss_score,
        speech_clarity_ratio=request.speech_clarity_ratio,
        visual_triage_icons=list(request.visual_triage_icons),
        extraction_confidence=extraction_confidence,
        fallback_triggered=False,
        fallback_reason=None,
        entrapment_reported=ENTRAPMENT_INJURY in suspected_injuries,
        airway_cardiac_emergency=bool(airway),
        airway_evidence=airway,
        triage_source=triage_source,
        caller_language=request.caller_language,
        translated_summary=translated_summary,
    )
