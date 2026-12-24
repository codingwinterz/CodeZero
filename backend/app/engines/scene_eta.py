"""Time for the ambulance to reach the crash. This leg is assumed unless a preset base is on file."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

from app.config import scene_eta_minutes
from app.engines.geo_live import PRESET_RADIUS_KM, estimate_road
from app.models.schemas import CrashTriggerRequest

BASES_PATH = Path(__file__).resolve().parent.parent / "data" / "ambulance_bases.json"


@dataclass(frozen=True)
class SceneLeg:
    minutes: float
    source: Literal["PRESET_BASE", "ASSUMED"]
    base_name: Optional[str] = None


def estimate_scene_leg(request: CrashTriggerRequest) -> SceneLeg:
    """Use the nearest preset ambulance base if there is one nearby, otherwise a configurable assumption."""
    if not os.getenv("CODEZERO_SCENE_ETA_MIN", "").strip():
        bases = json.loads(BASES_PATH.read_text(encoding="utf-8")).get(request.corridor_id, [])
        legs = [
            (*estimate_road(b["latitude"], b["longitude"], request.latitude, request.longitude), b["name"])
            for b in bases
        ]
        if legs:
            km, minutes, name = min(legs)
            if km <= PRESET_RADIUS_KM:
                return SceneLeg(minutes=minutes, source="PRESET_BASE", base_name=name)
    return SceneLeg(minutes=scene_eta_minutes(), source="ASSUMED")
