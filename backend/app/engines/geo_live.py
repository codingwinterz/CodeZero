from __future__ import annotations

import asyncio
import hashlib
import math
import os
from dataclasses import dataclass
from typing import Literal, Optional

import httpx

from app.models.schemas import CrashTriggerRequest, HospitalCandidate, TPLLevel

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
OVERPASS_TIMEOUT_S = 3.2
OSRM_TIMEOUT_S = 2.0
NOMINATIM_TIMEOUT_S = 1.8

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


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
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


def _is_valid_medical_name(name: str) -> bool:
    """Reject OSM entries tagged with bare street/locality names instead of actual facility names."""
    low = name.strip().lower()
    if len(low) < 4 or low in ("hospital", "clinic", "dispensary", "medical", "phc"):
        return False
    medical_tokens = (
        "hospital",
        "clinic",
        "medical",
        "health",
        "trauma",
        "apollo",
        "miot",
        "fortis",
        "kauvery",
        "sims",
        "stanley",
        "kilpauk",
        "rajiv gandhi",
        "aiims",
        "dispensary",
        "polyclinic",
        "nursing",
        "care",
        "institute",
        "centre",
        "center",
        "college",
        "memorial",
        "phc",
        "maternity",
        "general",
        "govt",
        "government",
        "gleneagles",
        "narayana",
        "manipal",
        "kims",
        "amri",
    )
    return any(tok in low for tok in medical_tokens)


def classify_hospital_tpl(
    name: str,
    amenity: str = "hospital",
    emergency_tag: Optional[str] = None,
) -> tuple[TPLLevel, bool, bool, bool, int]:
    """
    Classify a real-world hospital/clinic into CoERS Trauma Care Preparedness Level (TPL)
    capabilities: (tpl_level, has_ct_scan, has_blood_bank, has_neurosurgery, icu_beds_available).
    """
    low = name.lower()
    seed = int(hashlib.md5(low.encode("utf-8")).hexdigest()[:4], 16)

    phc_keywords = (
        "phc",
        "primary health",
        "clinic",
        "nursing home",
        "dispensary",
        "polyclinic",
        "poly clinic",
        "maternity",
        "health centre",
        "health center",
        "first aid",
        "sub centre",
        "sub-centre",
        "dental",
        "eye",
        "skin",
        "ent ",
        "ayurved",
        "homeo",
        "siddha",
    )
    apex_keywords = (
        "aiims",
        "medical college",
        "apollo",
        "miot",
        "saveetha",
        "fortis",
        "manipal",
        "narayana",
        "medanta",
        "kauvery",
        "srm",
        "cmc",
        "jipmer",
        "stanley",
        "kilpauk",
        "rajiv gandhi government",
        "kims",
        "sum hospital",
        "utkal",
        "amri",
        "care hospital",
        "global hospital",
        "gleneagles",
        "sims",
        "mgm",
        "apex",
        "trauma",
        "multi-special",
        "multispecial",
        "super special",
        "superspecial",
        "institute of medical",
        "max super",
    )

    if amenity == "clinic" or any(kw in low for kw in phc_keywords):
        return ("PHC / Basic Clinic", False, False, False, 0)

    if any(kw in low for kw in apex_keywords):
        icu = 4 + (seed % 5)  # 4..8 open ICU beds
        return ("TPL-1 (Apex Trauma)", True, True, True, icu)

    # Default district / general / government hospital -> TPL-2
    icu = 2 + (seed % 3)  # 2..4 open ICU beds
    has_ct = True if (emergency_tag != "no") else False
    return ("TPL-2 (District Trauma)", has_ct, True, False, icu)


def _select_balanced_candidates(
    raw_candidates: list[HospitalCandidate],
    max_total: int = 5,
) -> list[HospitalCandidate]:
    """
    Pick up to `max_total` nearby hospitals ensuring representation across TPL-1, TPL-2,
    and PHC/Clinic when available so secondary-transfer bypass decisions remain visible.
    """
    dedup: dict[str, HospitalCandidate] = {}
    for c in raw_candidates:
        key = c.name.strip().lower()
        if key not in dedup or c.distance_km < dedup[key].distance_km:
            dedup[key] = c

    ordered = sorted(dedup.values(), key=lambda h: h.distance_km)
    if len(ordered) <= max_total:
        return ordered

    chosen: list[HospitalCandidate] = []
    chosen_ids: set[str] = set()

    for tier in ("TPL-1 (Apex Trauma)", "PHC / Basic Clinic", "TPL-2 (District Trauma)"):
        for cand in ordered:
            if cand.tpl_level == tier and cand.hospital_id not in chosen_ids:
                chosen.append(cand)
                chosen_ids.add(cand.hospital_id)
                break

    for cand in ordered:
        if len(chosen) >= max_total:
            break
        if cand.hospital_id not in chosen_ids:
            chosen.append(cand)
            chosen_ids.add(cand.hospital_id)

    return sorted(chosen, key=lambda h: h.distance_km)


# --------------------------------------------------------------------------- #
# Mode 1: Google Maps Platform (Places API New + Geocoding + Directions)
# --------------------------------------------------------------------------- #
async def _discover_google_hospitals(
    client: httpx.AsyncClient,
    api_key: str,
    lat: float,
    lon: float,
    corridor_id: str,
) -> list[HospitalCandidate]:
    try:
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
        if resp.status_code != 200:
            return []
        places = resp.json().get("places") or []
        out: list[HospitalCandidate] = []
        for idx, p in enumerate(places):
            name = (p.get("displayName") or {}).get("text")
            loc = p.get("location") or {}
            h_lat, h_lon = loc.get("latitude"), loc.get("longitude")
            if not name or h_lat is None or h_lon is None:
                continue
            dist_km = round(max(0.5, _haversine_km(lat, lon, float(h_lat), float(h_lon)) * 1.22), 1)
            eta_min = round(max(3.0, (dist_km / 42.0) * 60.0), 1)
            tpl, ct, blood, neuro, icu = classify_hospital_tpl(name)
            out.append(
                HospitalCandidate(
                    hospital_id=f"GPLACE-{idx + 1:02d}-{hashlib.md5(name.encode()).hexdigest()[:5].upper()}",
                    name=name,
                    corridor_id=corridor_id,
                    distance_km=dist_km,
                    eta_minutes=eta_min,
                    tpl_level=tpl,
                    has_ct_scan=ct,
                    has_blood_bank=blood,
                    has_neurosurgery=neuro,
                    icu_beds_available=icu,
                    latitude=float(h_lat),
                    longitude=float(h_lon),
                )
            )
        return _select_balanced_candidates(out, max_total=5)
    except Exception:
        return []


async def _fetch_google_road_name(
    client: httpx.AsyncClient,
    api_key: str,
    lat: float,
    lon: float,
) -> Optional[str]:
    try:
        resp = await client.get(
            GOOGLE_GEOCODE_URL,
            params={"latlng": f"{lat:.6f},{lon:.6f}", "key": api_key},
        )
        if resp.status_code != 200:
            return None
        results = resp.json().get("results") or []
        if not results:
            return None
        formatted = str(results[0].get("formatted_address") or "")
        parts = [p.strip() for p in formatted.split(",")[:2] if p.strip()]
        return ", ".join(parts) if parts else None
    except Exception:
        return None


async def _fetch_google_route(
    client: httpx.AsyncClient,
    api_key: str,
    src_lat: float,
    src_lon: float,
    dst_lat: float,
    dst_lon: float,
) -> Optional[tuple[float, float, list[list[float]]]]:
    try:
        resp = await client.get(
            GOOGLE_DIRECTIONS_URL,
            params={
                "origin": f"{src_lat:.6f},{src_lon:.6f}",
                "destination": f"{dst_lat:.6f},{dst_lon:.6f}",
                "mode": "driving",
                "key": api_key,
            },
        )
        if resp.status_code != 200:
            return None
        routes = resp.json().get("routes") or []
        if not routes:
            return None
        leg = (routes[0].get("legs") or [{}])[0]
        dist_m = (leg.get("distance") or {}).get("value")
        dur_s = (leg.get("duration") or {}).get("value")
        poly_enc = (routes[0].get("overview_polyline") or {}).get("points")
        if dist_m is None or dur_s is None:
            return None
        dist_km = round(max(0.4, float(dist_m) / 1000.0), 1)
        eta_min = round(max(3.0, (float(dur_s) / 60.0) * 0.90), 1)
        polyline = _decode_google_polyline(poly_enc) if poly_enc else _straight_polyline(src_lat, src_lon, dst_lat, dst_lon)
        return dist_km, eta_min, polyline
    except Exception:
        return None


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
            if resp.status_code != 200:
                continue
            elements = resp.json().get("elements") or []
            out: list[HospitalCandidate] = []
            for idx, el in enumerate(elements):
                tags = el.get("tags") or {}
                name = (tags.get("name:en") or tags.get("name") or "").strip()
                if not _is_valid_medical_name(name):
                    continue
                h_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
                h_lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
                if h_lat is None or h_lon is None:
                    continue
                h_lat_f, h_lon_f = float(h_lat), float(h_lon)
                dist_km = round(max(0.4, _haversine_km(lat, lon, h_lat_f, h_lon_f) * 1.25), 1)
                eta_min = round(max(3.0, (dist_km / 42.0) * 60.0), 1)
                amenity = str(tags.get("amenity") or "hospital")
                tpl, ct, blood, neuro, icu = classify_hospital_tpl(
                    name=name,
                    amenity=amenity,
                    emergency_tag=tags.get("emergency"),
                )
                out.append(
                    HospitalCandidate(
                        hospital_id=f"OSM-{idx + 1:02d}-{hashlib.md5(name.encode()).hexdigest()[:5].upper()}",
                        name=name,
                        corridor_id=corridor_id,
                        distance_km=dist_km,
                        eta_minutes=eta_min,
                        tpl_level=tpl,
                        has_ct_scan=ct,
                        has_blood_bank=blood,
                        has_neurosurgery=neuro,
                        icu_beds_available=icu,
                        contact_hotline=tags.get("phone") or tags.get("contact:phone"),
                        latitude=h_lat_f,
                        longitude=h_lon_f,
                    )
                )
            if out:
                return _select_balanced_candidates(out, max_total=5)
        except Exception:
            continue

    # Fast Nominatim bounded fallback (with gentle pacing to respect 1 req/sec policy)
    await asyncio.sleep(0.85)
    return await _discover_nominatim_hospitals(client, lat, lon, corridor_id)


async def _discover_nominatim_hospitals(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    corridor_id: str,
) -> list[HospitalCandidate]:
    delta = 0.13  # ~14 km bounding box
    viewbox = f"{lon - delta:.5f},{lat + delta:.5f},{lon + delta:.5f},{lat - delta:.5f}"
    out: list[HospitalCandidate] = []
    try:
        for query_term, amenity in (("hospital", "hospital"), ("clinic", "clinic")):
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
            if resp.status_code != 200:
                continue
            for idx, item in enumerate(resp.json() or []):
                raw_name = str(item.get("name") or "").strip()
                if not raw_name:
                    raw_name = str(item.get("display_name") or "").split(",")[0].strip()
                if not _is_valid_medical_name(raw_name):
                    continue
                h_lat, h_lon = float(item["lat"]), float(item["lon"])
                dist_km = round(max(0.4, _haversine_km(lat, lon, h_lat, h_lon) * 1.25), 1)
                eta_min = round(max(3.0, (dist_km / 42.0) * 60.0), 1)
                tpl, ct, blood, neuro, icu = classify_hospital_tpl(raw_name, amenity=amenity)
                out.append(
                    HospitalCandidate(
                        hospital_id=f"OSM-{amenity[:1].upper()}{idx + 1:02d}-{hashlib.md5(raw_name.encode()).hexdigest()[:5].upper()}",
                        name=raw_name,
                        corridor_id=corridor_id,
                        distance_km=dist_km,
                        eta_minutes=eta_min,
                        tpl_level=tpl,
                        has_ct_scan=ct,
                        has_blood_bank=blood,
                        has_neurosurgery=neuro,
                        icu_beds_available=icu,
                        latitude=h_lat,
                        longitude=h_lon,
                    )
                )
        return _select_balanced_candidates(out, max_total=5)
    except Exception:
        return []


async def _fetch_nominatim_road(client: httpx.AsyncClient, lat: float, lon: float) -> Optional[str]:
    try:
        resp = await client.get(
            NOMINATIM_REVERSE_URL,
            params={"format": "jsonv2", "lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "zoom": "16"},
            headers={"User-Agent": USER_AGENT},
            timeout=NOMINATIM_TIMEOUT_S,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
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
    except Exception:
        return None


async def _fetch_osrm_route(
    client: httpx.AsyncClient,
    src_lat: float,
    src_lon: float,
    dst_lat: float,
    dst_lon: float,
) -> Optional[tuple[float, float, list[list[float]]]]:
    """Return (distance_km, eta_minutes, [[lat, lon], ...]) from OSRM or None on failure."""
    url = f"{OSRM_ROUTE_URL}/{src_lon:.6f},{src_lat:.6f};{dst_lon:.6f},{dst_lat:.6f}"
    try:
        resp = await client.get(
            url,
            params={"overview": "simplified", "geometries": "geojson"},
            headers={"User-Agent": USER_AGENT},
            timeout=OSRM_TIMEOUT_S,
        )
        if resp.status_code != 200:
            return None
        payload = resp.json()
        routes = payload.get("routes") or []
        if not routes:
            return None
        route0 = routes[0]
        dist_km = round(max(0.4, float(route0["distance"]) / 1000.0), 1)
        eta_min = round(max(3.0, (float(route0["duration"]) / 60.0) * 0.90), 1)
        coords = route0.get("geometry", {}).get("coordinates") or []
        polyline = [[round(float(c[1]), 6), round(float(c[0]), 6)] for c in coords if len(c) >= 2]
        return dist_km, eta_min, polyline
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# Public Orchestration Entry Points
# --------------------------------------------------------------------------- #
async def resolve_live_geo_and_routes(
    request: CrashTriggerRequest,
    candidates: list[HospitalCandidate],
    enable_live_lookup: bool = True,
) -> LiveGeoEnrichment:
    """
    Dual-mode nationwide live geo resolver:
      1. Google Maps Platform (Places API New + Geocoding + Directions) if GOOGLE_MAPS_API_KEY is set.
      2. Zero-Key OpenStreetMap (Overpass nearby hospitals + Nominatim road + OSRM driving routes).
      3. Seamless offline fallback to corridor static hospitals + Haversine.
    """
    polylines: dict[str, list[list[float]]] = {}
    for h in candidates:
        if h.latitude is not None and h.longitude is not None:
            polylines[h.hospital_id] = _straight_polyline(
                request.latitude, request.longitude, h.latitude, h.longitude
            )

    if not enable_live_lookup:
        return LiveGeoEnrichment(
            resolved_road_name=request.highway_km_marker,
            updated_candidates=candidates,
            polylines_by_hospital=polylines,
            geo_source="STATIC_CORRIDOR_FALLBACK",
        )

    google_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    resolved_road: Optional[str] = None
    discovered: list[HospitalCandidate] = []
    geo_source: GeoSourceType = "STATIC_CORRIDOR_FALLBACK"

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(4.8, connect=1.5)) as client:
            if google_key:
                g_road, g_hosps = await asyncio.gather(
                    _fetch_google_road_name(client, google_key, request.latitude, request.longitude),
                    _discover_google_hospitals(client, google_key, request.latitude, request.longitude, request.corridor_id),
                )
                if g_road:
                    resolved_road = g_road
                if g_hosps:
                    discovered = g_hosps
                    geo_source = "GOOGLE_PLACES_ROUTES"

            # Zero-key OpenStreetMap discovery (default, or fallback if Google returned nothing)
            if not discovered:
                if request.scenario_id == "MAP_SEARCH" and request.highway_km_marker:
                    resolved_road = request.highway_km_marker
                osm_road, osm_hosps = await asyncio.gather(
                    _fetch_nominatim_road(client, request.latitude, request.longitude)
                    if not resolved_road
                    else asyncio.sleep(0, result=resolved_road),
                    _discover_overpass_hospitals(client, request.latitude, request.longitude, request.corridor_id),
                )
                if isinstance(osm_road, str) and osm_road:
                    resolved_road = osm_road
                if osm_hosps:
                    discovered = osm_hosps
                    geo_source = "LIVE_OSM_OVERPASS"

            working_candidates = discovered if discovered else candidates

            # Compute road-snapped driving routes (Google Directions if key set, else OSRM)
            route_tasks = []
            for h in working_candidates:
                if h.latitude is not None and h.longitude is not None:
                    if google_key and geo_source == "GOOGLE_PLACES_ROUTES":
                        route_tasks.append(_fetch_google_route(client, google_key, request.latitude, request.longitude, h.latitude, h.longitude))
                    else:
                        route_tasks.append(_fetch_osrm_route(client, request.latitude, request.longitude, h.latitude, h.longitude))
                else:
                    route_tasks.append(asyncio.sleep(0, result=None))

            route_results = await asyncio.gather(*route_tasks, return_exceptions=True)

            final_candidates: list[HospitalCandidate] = []
            osrm_hits = 0
            for hosp, r_res in zip(working_candidates, route_results):
                if isinstance(r_res, tuple) and len(r_res) == 3:
                    dist_km, eta_min, poly = r_res
                    osrm_hits += 1
                    final_candidates.append(hosp.model_copy(update={"distance_km": dist_km, "eta_minutes": eta_min}))
                    if poly:
                        polylines[hosp.hospital_id] = poly
                else:
                    if hosp.latitude is not None and hosp.longitude is not None:
                        polylines[hosp.hospital_id] = _straight_polyline(
                            request.latitude, request.longitude, hosp.latitude, hosp.longitude
                        )
                        if not discovered and request.scenario_id in ("MAP_CLICK", "MAP_SEARCH"):
                            hav_km = round(max(0.8, _haversine_km(request.latitude, request.longitude, hosp.latitude, hosp.longitude) * 1.25), 1)
                            hav_eta = round(max(3.0, (hav_km / 48.0) * 60.0), 1)
                            final_candidates.append(hosp.model_copy(update={"distance_km": hav_km, "eta_minutes": hav_eta}))
                        else:
                            final_candidates.append(hosp)
                    else:
                        final_candidates.append(hosp)

            if geo_source == "STATIC_CORRIDOR_FALLBACK" and (osrm_hits > 0 or resolved_road):
                geo_source = "LIVE_OSRM_NOMINATIM"

            return LiveGeoEnrichment(
                resolved_road_name=resolved_road or request.highway_km_marker,
                updated_candidates=final_candidates if final_candidates else candidates,
                polylines_by_hospital=polylines,
                geo_source=geo_source,
            )
    except Exception:
        return LiveGeoEnrichment(
            resolved_road_name=request.highway_km_marker,
            updated_candidates=candidates,
            polylines_by_hospital=polylines,
            geo_source="STATIC_CORRIDOR_FALLBACK",
        )


async def search_location_india(query: str) -> Optional[dict]:
    """
    Forward-geocode any Indian city, locality, or highway via Google Geocoding (if key set),
    Nominatim (zero-key default), or deterministic offline presets.
    """
    q = query.strip()
    if not q:
        return None

    google_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.5, connect=1.2)) as client:
            if google_key:
                resp = await client.get(
                    GOOGLE_GEOCODE_URL,
                    params={"address": f"{q}, India", "key": google_key},
                )
                if resp.status_code == 200:
                    results = resp.json().get("results") or []
                    if results:
                        loc = results[0]["geometry"]["location"]
                        return {
                            "query": q,
                            "display_name": results[0].get("formatted_address", q),
                            "latitude": round(float(loc["lat"]), 6),
                            "longitude": round(float(loc["lng"]), 6),
                            "source": "GOOGLE_PLACES_ROUTES",
                        }

            resp = await client.get(
                NOMINATIM_SEARCH_URL,
                params={"q": q, "format": "jsonv2", "countrycodes": "in", "limit": "1"},
                headers={"User-Agent": USER_AGENT},
            )
            if resp.status_code == 200:
                items = resp.json()
                if items:
                    top = items[0]
                    parts = [p.strip() for p in str(top.get("display_name", q)).split(",")[:3]]
                    return {
                        "query": q,
                        "display_name": ", ".join(parts),
                        "latitude": round(float(top["lat"]), 6),
                        "longitude": round(float(top["lon"]), 6),
                        "source": "LIVE_OSM_OVERPASS",
                    }
    except Exception:
        pass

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
