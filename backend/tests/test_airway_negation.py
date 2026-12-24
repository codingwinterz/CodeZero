"""A2: airway/cardiac exception and simple negation handling."""

import pytest

from app.engines.tpl_router import route_to_tpl_hospital
from app.engines.voice_triage import extract_paramedic_vitals


def _vitals(make_request, text, **kw):
    return extract_paramedic_vitals(make_request(caller_transcript=text, **kw))


@pytest.mark.parametrize(
    "text",
    [
        "He is not breathing",
        "he isn't breathing please come",
        "I don't think he is breathing",
        "She has stopped breathing",
        "he cannot breathe",
        "he can't breathe",
        "There is no pulse",
        "I can't feel a pulse",
        "he is choking on blood",
        "cardiac arrest on the highway",
        "மூச்சு இல்லை",
        "सांस नहीं ले रहा है",
    ],
)
def test_airway_emergency_is_detected_and_critical(make_request, text):
    v = _vitals(make_request, text)
    assert v.airway_cardiac_emergency is True
    assert v.airway_evidence
    assert v.iss_risk_tier == "CRITICAL"
    assert v.consciousness_gcs <= 8


@pytest.mark.parametrize(
    "text",
    [
        "He is breathing and has a pulse",
        "he is not choking",
        "no breathing difficulty, he is talking",
        "breathing normally, not bleeding",
        "",
    ],
)
def test_normal_breathing_is_not_an_airway_emergency(make_request, text):
    assert _vitals(make_request, text).airway_cardiac_emergency is False


def test_airway_words_count_even_when_audio_is_too_noisy(make_request):
    v = _vitals(make_request, "[NOISE] not breathing [NOISE]", speech_clarity_ratio=0.1)
    assert v.fallback_triggered is True
    assert v.airway_cardiac_emergency is True
    assert v.iss_risk_tier == "CRITICAL"


def test_airway_icon_and_transcript_both_count(make_request):
    assert _vitals(make_request, "", visual_triage_icons=["Cardiac / Breathing"]).airway_cardiac_emergency
    assert _vitals(make_request, "no pulse", visual_triage_icons=["Severe Trauma"]).airway_cardiac_emergency
    assert not _vitals(make_request, "", visual_triage_icons=["Severe Trauma"]).airway_cardiac_emergency


def test_airway_emergency_goes_to_nearest_facility(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(),
        make_vitals(airway_cardiac_emergency=True, airway_evidence=["not breathing"]),
        [make_hospital("CLINIC", 6, capable=False), make_hospital("APEX", 14)],
    )
    assert d.recommendation == "STABILISE_FIRST"
    assert d.selected_hospital.hospital_id == "CLINIC"
    assert d.transfer_target.hospital_id == "APEX"
    reason = next(r for r in d.decision_reasons if r.code == "AIRWAY_CARDIAC_EMERGENCY")
    assert "not breathing" in reason.message


def test_airway_emergency_needs_no_transfer_when_nearest_is_capable(make_request, make_vitals, make_hospital):
    d = route_to_tpl_hospital(
        make_request(),
        make_vitals(airway_cardiac_emergency=True, airway_evidence=["no pulse"]),
        [make_hospital("APEX", 4), make_hospital("APEX2", 9)],
    )
    assert d.selected_hospital.hospital_id == "APEX"
    assert d.recommendation == "STABILISE_FIRST"
    assert d.transfer_target is None


def test_negated_findings_are_not_reported(make_request):
    v = _vitals(make_request, "He is not unconscious, no bleeding, talking to us")
    assert v.consciousness_gcs == 14
    assert v.bleeding_severity == "NONE"
    assert v.iss_risk_tier != "CRITICAL"


@pytest.mark.parametrize("text", ["no head injury", "no severe bleeding or head injury", "bleeding: none"])
def test_negated_injuries_and_bleeding(make_request, text):
    v = _vitals(make_request, text)
    assert v.bleeding_severity == "NONE"
    assert not any("Head" in i for i in v.suspected_injuries)


@pytest.mark.parametrize(
    "text",
    [
        "No he is unconscious",
        "no helmet and unconscious",
        "no bleeding but unconscious",
        "no bleeding and unconscious",
        "not moving, unconscious",
        "he is not conscious",
    ],
)
def test_negation_does_not_swallow_a_real_finding(make_request, text):
    assert _vitals(make_request, text).consciousness_gcs == 8


def test_tamil_and_hindi_negation_follow_the_word(make_request):
    assert _vitals(make_request, "மயக்கம் இல்லை").consciousness_gcs == 14
    assert _vitals(make_request, "बेहोश नहीं है").consciousness_gcs == 14
    assert _vitals(make_request, "ஒருவர் மயக்கமாக இருக்கிறார்").consciousness_gcs == 8
