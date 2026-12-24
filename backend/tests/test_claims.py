"""The app, docs and demo scripts say only what the code does."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRESET = "/api/crash/scenario/SCENARIO_1_NH48_TWO_WHEELER"
TEXT_FILES = [
    p
    for pattern in ("README.md", "docs/*.md", "backend/app/**/*.py", "backend/benchmarks/*.py",
                    "frontend/src/**/*.ts*", "submission_assets/*.py", "submission_assets/*.html")
    for p in ROOT.glob(pattern)
]


def _hits(pattern: str) -> list[str]:
    rx = re.compile(pattern, re.IGNORECASE)
    return [
        f"{p.relative_to(ROOT)}:{n}: {line.strip()[:90]}"
        for p in TEXT_FILES
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if rx.search(line)
    ]


@pytest.mark.parametrize("pattern", [
    r"immunity", r"rule 12\b", r"CMVR 2020", r"protection certificate", r"protection pass", r"tamper",
    r"verification QR", r"Good Samaritan Rules,? 2020", r"MoRTH Rules 2020",
])
def test_no_overstated_legal_wording(pattern):
    assert _hits(pattern) == []


def test_receipt_cites_the_right_law_and_its_limits(client):
    receipt = client.post(PRESET).json()["good_samaritan_pass"]
    assert "Section 134A, Motor Vehicles Act 1988" in receipt["statute_reference"]
    assert "Rules 168-169" in receipt["statute_reference"] and "G.S.R. 594(E)" in receipt["statute_reference"]
    assert receipt["record_note"] == "A timestamped record of voluntary assistance. It is not a legal instrument."


def test_helper_identity_is_never_stored(client):
    body = client.post("/api/crash/trigger", json={
        "latitude": 12.96, "longitude": 79.95, "peak_g_force": 6, "vehicle_type": "Two-Wheeler",
        "good_samaritan_name": "Named Helper", "good_samaritan_phone": "+91-9999900000",
    })
    assert body.status_code == 200
    stored = client.get(f"/api/incidents/{body.json()['incident_id']}").text
    for text in (body.text, stored):
        assert "Named Helper" not in text and "9999900000" not in text
