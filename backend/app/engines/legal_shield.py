from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from app.models.schemas import CrashTriggerRequest, GoodSamaritanPass

IST = timezone(timedelta(hours=5, minutes=30))

STATUTE_REFERENCE = (
    "Section 134A, Motor Vehicles Act 1988 (inserted by the 2019 Amendment); "
    "Rules 168-169, Central Motor Vehicles Rules 1989 (G.S.R. 594(E), 29 Sep 2020)"
)
RECORD_NOTE = "A timestamped record of voluntary assistance. It is not a legal instrument."

STATUTORY_RIGHTS_SUMMARY = [
    "Section 134A: protection from civil and criminal liability for help given in good faith.",
    "Rules 168-169: nobody can compel you to disclose your identity.",
    "Rules 168-169: you may leave the hospital without paying or completing admission formalities.",
]


def get_ist_timestamp() -> str:
    """Return current timestamp formatted in ISO-8601 IST (+05:30)."""
    return datetime.now(IST).isoformat(timespec="seconds")


def generate_good_samaritan_pass(
    request: CrashTriggerRequest,
    incident_id: str,
) -> GoodSamaritanPass:
    """Create a Good Samaritan Intake Receipt. The hash is unkeyed SHA-256, so it is a reference, not a signature."""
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
            "MVA-1988-SEC-134A",
        ]
    )
    verification_hash_sha256 = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    return GoodSamaritanPass(
        certificate_id=certificate_id,
        issued_at_ist=issued_at_ist,
        statute_reference=STATUTE_REFERENCE,
        corridor_id=request.corridor_id,
        latitude=request.latitude,
        longitude=request.longitude,
        gps_coordinates=gps_coordinates,
        verification_hash_sha256=verification_hash_sha256,
        record_note=RECORD_NOTE,
        statutory_rights_summary=list(STATUTORY_RIGHTS_SUMMARY),
        issuing_authority="CodeZero demo app. Not issued by MoRTH, CoERS or the police.",
    )
