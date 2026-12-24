from __future__ import annotations

import asyncio
import functools
import hashlib
import logging
import math
import os
import re
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal, Optional

import httpx

from app.config import demo_offline
from app.models.schemas import CrashTriggerRequest, HospitalCandidate

logger = logging.getLogger("codezero.geo")
# httpx logs full request URLs at INFO, and Google URLs contain the API key.
logging.getLogger("httpx").setLevel(logging.WARNING)

GeoSourceType = Literal[
    "GOOGLE_PLACES_ROUTES",
    "LIVE_OSM_OVERPASS",
    "LIVE_OSRM_NOMINATIM",
    "STATIC_CORRIDOR_FALLBACK",
]

NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URLS = (
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)
OSRM_ROUTE_URL = "https://router.project-osrm.org/route/v1/driving"
GOOGLE_PLACES_NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"
GOOGLE_GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
GOOGLE_DIRECTIONS_URL = "https://maps.googleapis.com/maps/api/directions/json"
USER_AGENT = "CodeZero-Emergency-Orchestrator/2.0 (IIT-Madras-RSIC-2027)"

DISCOVERY_RADIUS_M = 15000
PRESET_RADIUS_KM = 40.0
ROAD_DETOUR_FACTOR = 1.25
ESTIMATE_SPEED_KMPH = 42.0
OSRM_TIMEOUT_S = 2.0
NOMINATIM_TIMEOUT_S = 1.8
NOMINATIM_PACING_S = 0.85
# Hospital discovery stops here and presets are used, so a slow map service cannot stall the demo.
DISCOVERY_DEADLINE_S = 4.0
MAX_ROAD_NAME_CHARS = 200

# Offline fallback locations for common demo search queries
OFFLINE_SEARCH_PRESETS: dict[str, tuple[str, float, float]] = {
    "guindy": ("Guindy Industrial Estate, GST Road, Chennai", 13.0067, 80.2206),
    "sriperumbudur": ("NH-48 Sriperumbudur Flyover, Kanchipuram", 12.9675, 79.9419),
    "nh-48": ("NH-48 Chennai–Bengaluru Highway, Sriperumbudur", 12.9675, 79.9419),
    "bhubaneswar": ("NH-16 Khandagiri Square, Bhubaneswar, Odisha", 20.2569, 85.7792),
    "khordha": ("NH-16 Khordha Bypass, Odisha", 20.1825, 85.6164),
    "nh-16": ("NH-16 Khordha–Bhubaneswar Corridor, Odisha", 20.1825, 85.6164),
    "chennai": ("Anna Salai / Guindy Corridor, Chennai", 13.0102, 80.2155),
    "bengaluru": ("NH-44 Electronic City Elevated Expressway, Bengaluru", 12.8452, 77.6602),
    "hyderabad": ("NH-65 Miyapur–Kukatpally Corridor, Hyderabad", 17.4948, 78.3996),
    "mumbai": ("Western Express Highway, Andheri, Mumbai", 19.1197, 72.8464),
    "delhi": ("NH-48 Dhaula Kuan Corridor, New Delhi", 28.5921, 77.1615),
}


@dataclass
class LiveGeoEnrichment:
    resolved_road_name: Optional[str]
    updated_candidates: list[HospitalCandidate]
    polylines_by_hospital: dict[str, list[list[float]]]
    geo_source: GeoSourceType
    notice: Optional[str] = None


class MapServiceError(Exception):
    """A map service answered with an error status."""


_failed_services: ContextVar[Optional[set[str]]] = ContextVar("failed_services", default=None)


def _record_failure(service: str, exc: BaseException) -> None:
    # Type only: httpx error text can include the request URL and its API key.
    detail = str(exc) if isinstance(exc, MapServiceError) else type(exc).__name__
    logger.warning("%s lookup failed: %s", service, detail)
    failed = _failed_services.get()
    if failed is not None:
        failed.add(service)


def _logged_lookup(service: str, default=lambda: None):
    """Log a failed lookup, remember it for the on-screen notice, and return the default."""

    def wrap(fn):
        @functools.wraps(fn)
        async def inner(*args, **kwargs):
            try:
                return await fn(*args, **kwargs)
            except (httpx.HTTPError, MapServiceError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
                _record_failure(service, exc)
                return default()

        return inner

    return wrap


def _json_or_raise(resp: httpx.Response):
    if resp.status_code != 200:
        raise MapServiceError(f"HTTP {resp.status_code}")
    return resp.json()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _straight_polyline(lat1: float, lon1: float, lat2: float, lon2: float, steps: int = 8) -> list[list[float]]:
    return [
        [
            round(lat1 + (lat2 - lat1) * (i / steps), 6),
            round(lon1 + (lon2 - lon1) * (i / steps), 6),
        ]
        for i in range(steps + 1)
    ]


def _decode_google_polyline(encoded: str) -> list[list[float]]:
    """Decode an encoded Google Maps polyline string into [[lat, lon], ...]."""
    points: list[list[float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(encoded)
    while index < length:
        for is_lng in (False, True):
            shift = 0
            result = 0
            while index < length:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        points.append([round(lat / 1e5, 6), round(lng / 1e5, 6)])
    return points


_FACILITY_WORDS = re.compile(
    r"\b(?:hospitals?|medical|trauma|aiims|phc|health\s+(?:centre|center)|institute|multi-?special\w*)\b", re.IGNORECASE
)
# Facilities that would not normally stabilise a crash patient. Whole words only: "ent" must not match "Government".
_NOT_EMERGENCY_WORDS = re.compile(
    r"\b(?:clinics?|polyclinics?|dental|dentist|eye|netralaya|skin|ent|ayurved\w*|homoe?o\w*|siddha|unani|"
    r"maternity|fertility|diagnostics?|scans?|mri|labs?|laborator\w+|pharmacy|medicals|veterinary|physiotherapy)\b",
    re.IGNORECASE,
)


def is_plausible_emergency_facility(name: str) -> bool:
    """Keep names that look like general hospitals. This says nothing about CT, ICU or surgeons."""
    clean = name.strip()
    if clean.lower() in ("hospital", "medical", "phc"):
        return False
    return bool(_FACILITY_WORDS.search(clean)) and not _NOT_EMERGENCY_WORDS.search(clean)


def estimate_road(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Return (km, minutes) from straight-line distance when no routing service answered."""
    km = max(0.4, haversine_km(lat1, lon1, lat2, lon2) * ROAD_DETOUR_FACTOR)
    return round(km, 1), round(max(3.0, km / ESTIMATE_SPEED_KMPH * 60.0), 1)


def unverified_hospital(
    hospital_id: str,
    name: str,
    corridor_id: str,
    lat: float,
    lon: float,
    crash_lat: float,
    crash_lon: float,
    hotline: Optional[str] = None,
) -> HospitalCandidate:
    """A map result: location is known, capabilities are not. Never guess them from the name."""
    km, minutes = estimate_road(crash_lat, crash_lon, lat, lon)
    return HospitalCandidate(
        hospital_id=hospital_id,
        name=name,
        corridor_id=corridor_id,
        distance_km=km,
        eta_minutes=minutes,
        tpl_level="Unverified",
        has_ct_scan=None,
        has_blood_bank=None,
        has_neurosurgery=None,
        icu_beds_available=None,
        capability_source="UNVERIFIED",
        eta_source="ESTIMATE",
        contact_hotline=hotline,
        latitude=lat,
        longitude=lon,
    )


def _nearest_unique(candidates: list[HospitalCandidate], max_total: int = 5) -> list[HospitalCandidate]:
    dedup: dict[str, HospitalCandidate] = {}
    for c in sorted(candidates, key=lambda h: h.distance_km):
        dedup.setdefault(c.name.strip().lower(), c)
    return list(dedup.values())[:max_total]


def _with_estimated_eta(request: CrashTriggerRequest, h: HospitalCandidate) -> HospitalCandidate:
    km, minutes = estimate_road(request.latitude, request.longitude, h.latitude, h.longitude)
    return h.model_copy(update={"distance_km": km, "eta_minutes": minutes, "eta_source": "ESTIMATE"})


def _presets_near(request: CrashTriggerRequest, candidates: list[HospitalCandidate]) -> list[HospitalCandidate]:
    """Preset hospitals are only usable when the crash is actually near them."""
    return [
        h
        for h in candidates
        if h.latitude is not None
        and h.longitude is not None
        and haversine_km(request.latitude, request.longitude, h.latitude, h.longitude) <= PRESET_RADIUS_KM
    ]


# --------------------------------------------------------------------------- #
# Mode 1: Google Maps Platform (Places API New + Geocoding + Directions)
# --------------------------------------------------------------------------- #
@_logged_lookup("Google hospital", list)
async def _discover_google_hospitals(
    client: httpx.AsyncClient,
    api_key: str,
    lat: float,
    lon: float,
    corridor_id: str,
) -> list[HospitalCandidate]:
    resp = await client.post(
        GOOGLE_PLACES_NEARBY_URL,
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "places.id,places.displayName,places.location,places.formattedAddress",
        },
        json={
            "includedTypes": ["hospital"],
            "maxResultCount": 10,
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lon},
                    "radius": float(DISCOVERY_RADIUS_M),
                }
            },
        },
    )
    places = _json_or_raise(resp).get("places") or []
    out: list[HospitalCandidate] = []
    for idx, p in enumerate(places):
        name = (p.get("displayName") or {}).get("text")
        loc = p.get("location") or {}
        h_lat, h_lon = loc.get("latitude"), loc.get("longitude")
        if not name or h_lat is None or h_lon is None:
            continue
        if not is_plausible_emergency_facility(name):
            continue
        digest = hashlib.md5(name.encode()).hexdigest()[:5].upper()
        out.append(
            unverified_hospital(
                f"GPLACE-{idx + 1:02d}-{digest}", name, corridor_id, float(h_lat), float(h_lon), lat, lon
            )
        )
    return _nearest_unique(out)


@_logged_lookup("Google road name")
async def _fetch_google_road_name(
    client: httpx.AsyncClient,
    api_key: str,
    lat: float,
    lon: float,
) -> Optional[str]:
    resp = await client.get(
        GOOGLE_GEOCODE_URL,
        params={"latlng": f"{lat:.6f},{lon:.6f}", "key": api_key},
    )
    results = _json_or_raise(resp).get("results") or []
    if not results:
        return None
    formatted = str(results[0].get("formatted_address") or "")
    parts = [p.strip() for p in formatted.split(",")[:2] if p.strip()]
    return ", ".join(parts) if parts else None


@_logged_lookup("Google route")
async def _fetch_google_route(
    client: httpx.AsyncClient,
    api_key: str,
    src_lat: float,
    src_lon: float,
    dst_lat: float,
    dst_lon: float,
) -> Optional[tuple[float, float, list[list[float]]]]:
    resp = await client.get(
        GOOGLE_DIRECTIONS_URL,
        params={
            "origin": f"{src_lat:.6f},{src_lon:.6f}",
            "destination": f"{dst_lat:.6f},{dst_lon:.6f}",
            "mode": "driving",
            "key": api_key,
        },
    )
    routes = _json_or_raise(resp).get("routes") or []
    if not routes:
        return None
    leg = (routes[0].get("legs") or [{}])[0]
    dist_m = (leg.get("distance") or {}).get("value")
    dur_s = (leg.get("duration") or {}).get("value")
    poly_enc = (routes[0].get("overview_polyline") or {}).get("points")
    if dist_m is None or dur_s is None:
        return None
    dist_km = round(max(0.4, float(dist_m) / 1000.0), 1)
    eta_min = round(max(3.0, (float(dur_s) / 60.0)), 1)
    polyline = _decode_google_polyline(poly_enc) if poly_enc else _straight_polyline(src_lat, src_lon, dst_lat, dst_lon)
    return dist_km, eta_min, polyline


# --------------------------------------------------------------------------- #
# Mode 2: Zero-Key Live OpenStreetMap (Overpass + Nominatim + OSRM)
# --------------------------------------------------------------------------- #
async def _discover_overpass_hospitals(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    corridor_id: str,
) -> list[HospitalCandidate]:
    query = (
        f"[out:json][timeout:3];"
        f"("
        f'node["amenity"="hospital"](around:14000,{lat:.6f},{lon:.6f});'
        f'way["amenity"="hospital"](around:14000,{lat:.6f},{lon:.6f});'
        f'node["amenity"="clinic"](around:5000,{lat:.6f},{lon:.6f});'
        f");"
        f"out center 55;"
    )
    for mirror_url in OVERPASS_URLS:
        try:
            resp = await client.post(
                mirror_url,
                data={"data": query},
                headers={"User-Agent": USER_AGENT},
                timeout=2.4,
            )
            elements = _json_or_raise(resp).get("elements") or []
            out: list[HospitalCandidate] = []
            for idx, el in enumerate(elements):
                tags = el.get("tags") or {}
                name = (tags.get("name:en") or tags.get("name") or "").strip()
                if not is_plausible_emergency_facility(name):
                    continue
                h_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
                h_lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
                if h_lat is None or h_lon is None:
                    continue
                digest = hashlib.md5(name.encode()).hexdigest()[:5].upper()
                out.append(
                    unverified_hospital(
                        f"OSM-{idx + 1:02d}-{digest}", name, corridor_id, float(h_lat), float(h_lon), lat, lon,
                        hotline=tags.get("phone") or tags.get("contact:phone"),
                    )
                )
            if out:
                return _nearest_unique(out)
        except (httpx.HTTPError, MapServiceError, ValueError, KeyError, TypeError, AttributeError) as exc:
            _record_failure("Overpass hospital", exc)

    # Fast Nominatim bounded fallback (with gentle pacing to respect 1 req/sec policy)
    await asyncio.sleep(NOMINATIM_PACING_S)
    return await _discover_nominatim_hospitals(client, lat, lon, corridor_id)


@_logged_lookup("Nominatim hospital", list)
async def _discover_nominatim_hospitals(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    corridor_id: str,
) -> list[HospitalCandidate]:
    delta = 0.13  # ~14 km bounding box
    viewbox = f"{lon - delta:.5f},{lat + delta:.5f},{lon + delta:.5f},{lat - delta:.5f}"
    out: list[HospitalCandidate] = []
    for query_term in ("hospital", "primary health centre"):
        resp = await client.get(
            NOMINATIM_SEARCH_URL,
            params={
                "q": query_term,
                "format": "jsonv2",
                "viewbox": viewbox,
                "bounded": "1",
                "limit": "8",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=1.8,
        )
        for idx, item in enumerate(_json_or_raise(resp) or []):
            raw_name = str(item.get("name") or "").strip()
            if not raw_name:
                raw_name = str(item.get("display_name") or "").split(",")[0].strip()
            if not is_plausible_emergency_facility(raw_name):
                continue
            digest = hashlib.md5(raw_name.encode()).hexdigest()[:5].upper()
            out.append(
                unverified_hospital(
                    f"OSM-H{idx + 1:02d}-{digest}", raw_name, corridor_id,
                    float(item["lat"]), float(item["lon"]), lat, lon,
                )
            )
    return _nearest_unique(out)


@_logged_lookup("Nominatim road name")
async def _fetch_nominatim_road(client: httpx.AsyncClient, lat: float, lon: float) -> Optional[str]:
    resp = await client.get(
        NOMINATIM_REVERSE_URL,
        params={"format": "jsonv2", "lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "zoom": "16"},
        headers={"User-Agent": USER_AGENT},
        timeout=NOMINATIM_TIMEOUT_S,
    )
    data = _json_or_raise(resp)
    addr = data.get("address") or {}
    road = addr.get("road") or addr.get("highway") or addr.get("neighbourhood") or addr.get("suburb")
    locality = addr.get("town") or addr.get("city") or addr.get("county") or addr.get("state_district")
    if road and locality:
        return f"{road}, {locality}"
    if road:
        return str(road)
    if data.get("display_name"):
        parts = [p.strip() for p in str(data["display_name"]).split(",")[:2]]
        return ", ".join(parts)
    return None


@_logged_lookup("OSRM route")
async def _fetch_osrm_route(
    client: httpx.AsyncClient,
    src_lat: float,
    src_lon: float,
    dst_lat: float,
    dst_lon: float,
) -> Optional[tuple[float, float, list[list[float]]]]:
    """Return (distance_km, eta_minutes, [[lat, lon], ...]) from OSRM or None on failure."""
    url = f"{OSRM_ROUTE_URL}/{src_lon:.6f},{src_lat:.6f};{dst_lon:.6f},{dst_lat:.6f}"
    resp = await client.get(
        url,
        params={"overview": "simplified", "geometries": "geojson"},
        headers={"User-Agent": USER_AGENT},
        timeout=OSRM_TIMEOUT_S,
    )
    payload = _json_or_raise(resp)
    routes = payload.get("routes") or []
    if not routes:
        return None
    route0 = routes[0]
    dist_km = round(max(0.4, float(route0["distance"]) / 1000.0), 1)
    eta_min = round(max(3.0, (float(route0["duration"]) / 60.0)), 1)
    coords = route0.get("geometry", {}).get("coordinates") or []
    polyline = [[round(float(c[1]), 6), round(float(c[0]), 6)] for c in coords if len(c) >= 2]
    return dist_km, eta_min, polyline


# --------------------------------------------------------------------------- #
# Public Orchestration Entry Points
# --------------------------------------------------------------------------- #
def _straight_lines(request: CrashTriggerRequest, hospitals: list[HospitalCandidate]) -> dict[str, list[list[float]]]:
    return {
        h.hospital_id: _straight_polyline(request.latitude, request.longitude, h.latitude, h.longitude)
        for h in hospitals
        if h.latitude is not None and h.longitude is not None
    }


def _preset_only(request: CrashTriggerRequest, presets: list[HospitalCandidate], notice: str) -> LiveGeoEnrichment:
    if not presets:
        notice += f" No preset hospital is within {PRESET_RADIUS_KM:.0f} km of this location."
    return LiveGeoEnrichment(
        resolved_road_name=request.highway_km_marker,
        updated_candidates=[_with_estimated_eta(request, h) for h in presets],
        polylines_by_hospital=_straight_lines(request, presets),
        geo_source="STATIC_CORRIDOR_FALLBACK",
        notice=notice,
    )


async def _within_deadline(*lookups) -> list:
    """Run lookups together, keep what finished before the deadline, and use None for the rest."""
    tasks = [asyncio.ensure_future(c) for c in lookups]
    done, pending = await asyncio.wait(tasks, timeout=DISCOVERY_DEADLINE_S)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
        _record_failure("Map service", TimeoutError())
    return [t.result() if t in done else None for t in tasks]


async def resolve_live_geo_and_routes(
    request: CrashTriggerRequest,
    candidates: list[HospitalCandidate],
    enable_live_lookup: bool = True,
) -> LiveGeoEnrichment:
    """
    Find hospitals and drive times for a crash location:
      1. Google (Places, Geocoding, Directions) if GOOGLE_MAPS_API_KEY is set.
      2. OpenStreetMap (Overpass, Nominatim, OSRM) otherwise, or if Google finds nothing.
      3. Preset hospitals near the crash with straight-line estimates if the services fail.
    Anything that failed is logged and reported in `notice`.
    """
    if not enable_live_lookup:
        return LiveGeoEnrichment(
            resolved_road_name=request.highway_km_marker,
            updated_candidates=candidates,
            polylines_by_hospital=_straight_lines(request, candidates),
            geo_source="STATIC_CORRIDOR_FALLBACK",
        )

    presets = _presets_near(request, candidates)
    if demo_offline():
        return _preset_only(request, presets, "Offline demo mode, using preset data.")

    failed: set[str] = set()
    token = _failed_services.set(failed)
    try:
        return await _live_lookup(request, presets, failed)
    except Exception as exc:  # last resort: a lookup bug must never stop a dispatch
        logger.error("Live lookup crashed: %s", type(exc).__name__)
        return _preset_only(request, presets, "Map services offline, using preset data.")
    finally:
        _failed_services.reset(token)


async def _live_lookup(
    request: CrashTriggerRequest,
    presets: list[HospitalCandidate],
    failed: set[str],
) -> LiveGeoEnrichment:
    google_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    lat, lon = request.latitude, request.longitude
    road: Optional[str] = request.highway_km_marker if request.scenario_id == "MAP_SEARCH" else None
    discovered: list[HospitalCandidate] = []
    source: GeoSourceType = "STATIC_CORRIDOR_FALLBACK"

    async def known_road() -> Optional[str]:
        return road

    async with httpx.AsyncClient(timeout=httpx.Timeout(4.8, connect=1.5)) as client:
        if google_key:
            google_road, google_hospitals = await _within_deadline(
                _fetch_google_road_name(client, google_key, lat, lon),
                _discover_google_hospitals(client, google_key, lat, lon, request.corridor_id),
            )
            road = road or google_road
            if google_hospitals:
                discovered, source = google_hospitals, "GOOGLE_PLACES_ROUTES"
        if not discovered:
            osm_road, osm_hospitals = await _within_deadline(
                known_road() if road else _fetch_nominatim_road(client, lat, lon),
                _discover_overpass_hospitals(client, lat, lon, request.corridor_id),
            )
            road = road or osm_road
            if osm_hospitals:
                discovered, source = osm_hospitals, "LIVE_OSM_OVERPASS"

        # Preset hospitals near the crash have known capabilities; map results never do.
        known = {h.name.strip().lower() for h in presets}
        hospitals = presets + [h for h in discovered if h.name.strip().lower() not in known]
        use_google = source == "GOOGLE_PLACES_ROUTES"
        routes = await asyncio.gather(
            *(
                _fetch_google_route(client, google_key, lat, lon, h.latitude, h.longitude)
                if use_google
                else _fetch_osrm_route(client, lat, lon, h.latitude, h.longitude)
                for h in hospitals
            )
        )

    polylines = _straight_lines(request, hospitals)
    final: list[HospitalCandidate] = []
    for h, route in zip(hospitals, routes):
        if route is None:
            final.append(_with_estimated_eta(request, h))
            continue
        km, minutes, line = route
        final.append(h.model_copy(update={
            "distance_km": km, "eta_minutes": minutes, "eta_source": "GOOGLE" if use_google else "OSRM",
        }))
        if line:
            polylines[h.hospital_id] = line

    routed = sum(r is not None for r in routes)
    if not discovered and not routed:
        return _preset_only(request, presets, "Map services offline, using preset data.")
    notes = []
    if not discovered:
        source = "LIVE_OSRM_NOMINATIM"
        notes.append("Hospital search unavailable, using preset hospitals.")
    if routed < len(hospitals):
        notes.append("Some road routes unavailable, so those drive times are straight-line estimates.")
    if failed:
        logger.info("Continuing without: %s", ", ".join(sorted(failed)))
    return LiveGeoEnrichment(
        resolved_road_name=(road or request.highway_km_marker or "")[:MAX_ROAD_NAME_CHARS] or None,
        updated_candidates=final,
        polylines_by_hospital=polylines,
        geo_source=source,
        notice=" ".join(notes) or None,
    )


async def search_location_india(query: str) -> Optional[dict]:
    """
    Forward-geocode any Indian city, locality, or highway via Google Geocoding (if key set),
    Nominatim (zero-key default), or deterministic offline presets.
    """
    q = query.strip()
    if not q:
        return None

    if not demo_offline():
        live = await _search_live(q)
        if live:
            return live

    # Offline fallback presets
    low = q.lower()
    for key, (label, lat, lon) in OFFLINE_SEARCH_PRESETS.items():
        if key in low:
            return {
                "query": q,
                "display_name": label,
                "latitude": lat,
                "longitude": lon,
                "source": "STATIC_CORRIDOR_FALLBACK",
            }
    return None


@_logged_lookup("Location search")
async def _search_live(q: str) -> Optional[dict]:
    google_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    async with httpx.AsyncClient(timeout=httpx.Timeout(2.5, connect=1.2)) as client:
        if google_key:
            resp = await client.get(GOOGLE_GEOCODE_URL, params={"address": f"{q}, India", "key": google_key})
            results = _json_or_raise(resp).get("results") or []
            if results:
                loc = results[0]["geometry"]["location"]
                return {
                    "query": q,
                    "display_name": results[0].get("formatted_address", q)[:MAX_ROAD_NAME_CHARS],
                    "latitude": round(float(loc["lat"]), 6),
                    "longitude": round(float(loc["lng"]), 6),
                    "source": "GOOGLE_PLACES_ROUTES",
                }
        resp = await client.get(
            NOMINATIM_SEARCH_URL,
            params={"q": q, "format": "jsonv2", "countrycodes": "in", "limit": "1"},
            headers={"User-Agent": USER_AGENT},
        )
        items = _json_or_raise(resp)
        if not items:
            return None
        top = items[0]
        parts = [p.strip() for p in str(top.get("display_name", q)).split(",")[:3]]
        return {
            "query": q,
            "display_name": ", ".join(parts)[:MAX_ROAD_NAME_CHARS],
            "latitude": round(float(top["lat"]), 6),
            "longitude": round(float(top["lon"]), 6),
            "source": "LIVE_OSM_OVERPASS",
        }
