from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from app.models.schemas import CrashTriggerRequest, GoodSamaritanPass

IST = timezone(timedelta(hours=5, minutes=30))

STATUTE_REFERENCE = (
    "Motor Vehicles (Amendment) Act, 2019 — Section 134A & "
    "Central Motor Vehicles Rules, 2020 (Rule 12: Protection of Good Samaritans)"
)

STATUTORY_RIGHTS_SUMMARY = [
    (
        "Full Civil & Criminal Immunity (MVA 2019, Sec. 134A(1)): Good Samaritans rendering "
        "good-faith emergency care or transport to a crash victim cannot be held liable for "
        "any civil or criminal action."
    ),
    (
        "Right to Anonymity & Immediate Exit (CMVR 2020, Rule 12): You may leave the receiving "
        "hospital immediately after handing over the victim without disclosing your name, "
        "residential address, phone number, or ID proof."
    ),
    (
        "No Police Detention or Forced Court Visits: Police cannot detain you at the crash site "
        "or hospital. Any voluntary witness examination must be recorded in a single session "
        "at a time and place of your convenience."
    ),
    (
        "Zero Financial Liability at Hospitals: Public and private hospitals are statutorily "
        "prohibited from demanding admission deposits, registration fees, or delaying emergency "
        "stabilization for Good Samaritan bring-ins."
    ),
]


def get_ist_timestamp() -> str:
    """Return current timestamp formatted in ISO-8601 IST (+05:30)."""
    return datetime.now(IST).isoformat(timespec="seconds")


def generate_good_samaritan_pass(
    request: CrashTriggerRequest,
    incident_id: str,
) -> GoodSamaritanPass:
    """Generate a tamper-evident Good Samaritan Protection Certificate under MVA 2019 Sec. 134A."""
    now_ist = datetime.now(IST)
    issued_at_ist = now_ist.isoformat(timespec="seconds")
    date_token = now_ist.strftime("%Y%m%d")
    unique_suffix = uuid.uuid4().hex[:8].upper()
    certificate_id = f"GS-MVA134A-{date_token}-{unique_suffix}"

    gps_coordinates = f"{request.latitude:.6f}° N, {request.longitude:.6f}° E"

    canonical_payload = "|".join(
        [
            certificate_id,
            issued_at_ist,
            incident_id,
            request.corridor_id,
            f"{request.latitude:.6f}",
            f"{request.longitude:.6f}",
            request.good_samaritan_name.strip(),
            "MVA-2019-SEC-134A",
        ]
    )
    verification_hash_sha256 = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    return GoodSamaritanPass(
        certificate_id=certificate_id,
        issued_at_ist=issued_at_ist,
        statute_reference=STATUTE_REFERENCE,
        responder_name=request.good_samaritan_name.strip() or "Anonymous Citizen Responder",
        corridor_id=request.corridor_id,
        latitude=request.latitude,
        longitude=request.longitude,
        gps_coordinates=gps_coordinates,
        verification_hash_sha256=verification_hash_sha256,
        statutory_rights_summary=list(STATUTORY_RIGHTS_SUMMARY),
        issuing_authority="CodeZero Digital Legal Shield • MoRTH / CoERS Good Samaritan Protocol",
    )
