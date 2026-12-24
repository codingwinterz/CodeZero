from __future__ import annotations

import pytest

from app.models.schemas import CrashTriggerRequest, HospitalCandidate, ParamedicVitals


@pytest.fixture
def make_request():
    def _make(**overrides) -> CrashTriggerRequest:
        data = {
            "corridor_id": "NH-48_CHENNAI",
            "latitude": 12.9675,
            "longitude": 79.9419,
            "peak_g_force": 5.0,
            "vehicle_type": "Four-Wheeler-Car",
            "caller_language": "English",
            "speech_clarity_ratio": 0.85,
        }
        data.update(overrides)
        return CrashTriggerRequest(**data)

    return _make


@pytest.fixture
def make_hospital():
    def _make(hospital_id: str, eta: float, capable: bool = True, **overrides) -> HospitalCandidate:
        data = {
            "hospital_id": hospital_id,
            "name": f"Hospital {hospital_id}",
            "corridor_id": "NH-48_CHENNAI",
            "distance_km": eta,
            "eta_minutes": eta,
            "tpl_level": "TPL-1 (Apex Trauma)" if capable else "PHC / Basic Clinic",
            "has_ct_scan": capable,
            "has_blood_bank": capable,
            "has_neurosurgery": capable,
            "icu_beds_available": 4 if capable else 0,
        }
        data.update(overrides)
        return HospitalCandidate(**data)

    return _make


@pytest.fixture
def make_vitals():
    def _make(tier: str = "CRITICAL", **overrides) -> ParamedicVitals:
        data = {
            "consciousness_gcs": 8 if tier == "CRITICAL" else 14,
            "estimated_age_sex": "Male ~30",
            "blood_pressure": "100/70 mmHg",
            "suspected_injuries": ["Suspected Femur Fracture"],
            "bleeding_severity": "MODERATE",
            "iss_risk_tier": tier,
            "estimated_iss_score": 30 if tier == "CRITICAL" else 9,
            "extraction_confidence": 0.9,
            "fallback_triggered": False,
            "triage_source": "test",
            "caller_language": "English",
            "translated_summary": "test",
        }
        data.update(overrides)
        return ParamedicVitals(**data)

    return _make
