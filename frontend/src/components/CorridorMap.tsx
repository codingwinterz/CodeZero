import { useEffect, useRef, useState, type FormEvent } from "react";
import L from "leaflet";
import { CORRIDOR_OUTLINES } from "../generated/corridors";
import type { CodeZeroState, GeoSource, HospitalStatus } from "../types";

const OSM_CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>';
const TILE_CREDIT = `<a href="https://openfreemap.org">OpenFreeMap</a> &copy; <a href="https://www.openmaptiles.org/">OpenMapTiles</a> ${OSM_CREDIT}`;
const TILE_RETRY_MS = 20_000;
const DEFAULT_CENTER: [number, number] = [12.975, 79.96];

function geoBadgeMeta(source?: GeoSource): { label: string; cls: string } {
  if (source === "GOOGLE_PLACES_ROUTES") {
    return {
      label: "GOOGLE PLACES + ROUTES",
      cls: "border-emerald-500/45 bg-emerald-500/15 text-emerald-300",
    };
  }
  if (source === "LIVE_OSM_OVERPASS" || source === "LIVE_OSRM_NOMINATIM") {
    return {
      label: "LIVE OSM + OVERPASS",
      cls: "border-cyan-500/45 bg-cyan-500/15 text-cyan-300",
    };
  }
  return {
    label: "PRESET DATA",
    cls: "border-slate-700 bg-slate-800 text-slate-300",
  };
}

const STATUS_ICON: Record<HospitalStatus, { color: string; label: string }> = {
  SELECTED: { color: "#10B981", label: "GO" },
  STABILISE_FIRST: { color: "#F59E0B", label: "1st" },
  TRANSFER_TARGET: { color: "#38BDF8", label: "2nd" },
  STANDBY: { color: "#94A3B8", label: "H" },
  REJECTED: { color: "#F43F5E", label: "✕" },
  UNVERIFIED: { color: "#94A3B8", label: "?" },
};

const LEGEND: [HospitalStatus, string][] = [
  ["SELECTED", "Chosen hospital"],
  ["STABILISE_FIRST", "Go here first"],
  ["TRANSFER_TARGET", "Then transfer here"],
  ["REJECTED", "Ruled out"],
  ["STANDBY", "Not chosen"],
  ["UNVERIFIED", "Capabilities unknown"],
];

/** Names come from OpenStreetMap or the request, so escape them before building popup HTML. */
function esc(text: string): string {
  return text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

function capability(value: boolean | null): string {
  return value == null ? "?" : value ? "yes" : "no";
}

function createHospitalIcon(status: HospitalStatus): L.DivIcon {
  const { color, label } = STATUS_ICON[status];
  return L.divIcon({
    className: "",
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    html: `<div style="width:28px;height:28px;border-radius:7px;background:#090D16;border:2px solid ${color};color:${color};display:flex;align-items:center;justify-content:center;font-family:'JetBrains Mono',monospace;font-size:10px;font-weight:800;box-shadow:0 0 12px ${color}55;">${label}</div>`,
  });
}

/** Name label above or below a marker, on the side away from the crash. */
function addLabel(marker: L.Marker, html: string, color: string, above: boolean) {
  marker.bindTooltip(html, {
    permanent: true,
    direction: above ? "top" : "bottom",
    offset: [0, above ? -14 : 14],
    opacity: 1,
    className: "cz-map-label",
  });
  marker.on("add", () => marker.getTooltip()?.getElement()?.style.setProperty("--label", color));
}

const CRASH_RADAR_ICON = L.divIcon({
  className: "",
  iconSize: [24, 24],
  iconAnchor: [12, 12],
  html: `<div class="cz-radar-wrap"><div class="cz-radar-ring"></div><div class="cz-radar-core"></div></div>`,
});

export function CorridorMap({
  state,
  onMapClick,
  onSearchLocation,
  busy,
  expanded = false,
  layoutKey = "",
}: {
  state: CodeZeroState;
  onMapClick: (lat: number, lon: number) => void;
  onSearchLocation: (query: string) => void;
  busy: boolean;
  expanded?: boolean;
  layoutKey?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  // What the view was last fitted to. Cleared once the user moves the map.
  const fitRef = useRef<{ bounds: L.LatLngBounds; options: L.FitBoundsOptions } | null>(null);
  const onMapClickRef = useRef(onMapClick);
  onMapClickRef.current = onMapClick;

  const [searchText, setSearchText] = useState("");
  const [tiles, setTiles] = useState<"loading" | "shown" | "missing">("loading");

  // Initialize Leaflet map + ResizeObserver so side panel toggles never leave grey tiles
  useEffect(() => {
    const el = containerRef.current;
    if (!el || mapRef.current) return;

    const map = L.map(el, {
      center: DEFAULT_CENTER,
      zoom: 11,
      zoomControl: true,
      attributionControl: true,
      zoomSnap: 0.25,
    });

    const group = L.layerGroup().addTo(map);
    map.on("click", (e: L.LeafletMouseEvent) => {
      onMapClickRef.current(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    });

    const ro = new ResizeObserver(() => {
      map.invalidateSize({ animate: false });
      // The decision banner above resizes the map just after a new incident, so fit again.
      if (fitRef.current) map.fitBounds(fitRef.current.bounds, { ...fitRef.current.options, animate: false });
    });
    ro.observe(el);
    const userMoved = () => {
      fitRef.current = null;
    };
    el.addEventListener("pointerdown", userMoved);
    el.addEventListener("wheel", userMoved, { passive: true });

    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      ro.disconnect();
      el.removeEventListener("pointerdown", userMoved);
      el.removeEventListener("wheel", userMoved);
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  // The background map needs only the browser's own internet, so it does not depend on preset-data mode.
  // Without it, keep trying: the highway outline below stands in until it arrives.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const abort = new AbortController();
    let layer: L.Layer | null = null;
    let busy = false;
    const load = async () => {
      if (layer || busy) return;
      busy = true;
      try {
        const { addBasemap } = await import("../lib/basemap");
        layer = await addBasemap(map, abort.signal, (ok) => setTiles(ok ? "shown" : "missing"));
      } catch (err) {
        if (!abort.signal.aborted) {
          console.warn("Background map not loaded:", err);
          setTiles("missing");
        }
      } finally {
        busy = false;
      }
    };
    void load();
    const retry = window.setInterval(load, TILE_RETRY_MS);
    window.addEventListener("online", load);
    return () => {
      abort.abort();
      window.clearInterval(retry);
      window.removeEventListener("online", load);
      layer?.remove();
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || tiles === "loading") return;
    const credit = tiles === "shown" ? TILE_CREDIT : OSM_CREDIT;
    map.attributionControl.addAttribution(credit);
    const outline = L.layerGroup();
    if (tiles === "missing") {
      for (const { road, points, places } of CORRIDOR_OUTLINES) {
        L.polyline(points, { color: "#8A7440", weight: 5, opacity: 0.8, interactive: false })
          .bindTooltip(road, { permanent: true, direction: "center", className: "cz-map-place" })
          .addTo(outline);
        for (const { name, at } of places) {
          L.circleMarker(at, { radius: 3, color: "#CBD5E1", weight: 1, fillOpacity: 1, interactive: false })
            .bindTooltip(name, { permanent: true, direction: "right", className: "cz-map-place" })
            .addTo(outline);
        }
      }
      outline.addTo(map);
    }
    return () => {
      // The map itself may already be gone when the page closes.
      if (mapRef.current !== map) return;
      map.attributionControl.removeAttribution(credit);
      outline.remove();
    };
  }, [tiles]);

  // Re-invalidate map size cleanly after sidebar CSS transitions (200ms) or tab switches
  useEffect(() => {
    const t1 = window.setTimeout(() => mapRef.current?.invalidateSize({ animate: false }), 60);
    const t2 = window.setTimeout(() => mapRef.current?.invalidateSize({ animate: false }), 240);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, [expanded, layoutKey]);

  // Render crash marker, road-snapped route polyline, and discovered hospitals
  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();
    fitRef.current = null;
    if (!state.incident_active || !state.crash_input) return;

    const crashPos: [number, number] = [state.crash_input.latitude, state.crash_input.longitude];
    const bounds = L.latLngBounds([crashPos]);

    const crash = L.marker(crashPos, { icon: CRASH_RADAR_ICON, zIndexOffset: 500 });
    crash.bindTooltip("Crash", { permanent: true, direction: "left", offset: [-14, 0], opacity: 1, className: "cz-map-label" });
    crash
      .bindPopup(
        `<div style="font-size:12px;line-height:1.45">
          <div style="font-weight:800;color:#F43F5E;margin-bottom:2px">CRASH PIN · ${state.incident_id ?? ""}</div>
          <div>${esc(state.resolved_road_name ?? state.crash_input.highway_km_marker ?? state.corridor_id ?? "")}</div>
          <div style="font-family:monospace;color:#94A3B8;margin-top:3px">${crashPos[0].toFixed(5)}°N, ${crashPos[1].toFixed(5)}°E · ${state.crash_input.peak_g_force.toFixed(1)}G</div>
        </div>`,
      )
      .addTo(group);

    const selectedHosp = state.selected_hospital;
    if (selectedHosp && selectedHosp.latitude != null && selectedHosp.longitude != null) {
      const routeCoords: [number, number][] =
        state.route_polyline && state.route_polyline.length >= 2
          ? state.route_polyline
          : [crashPos, [selectedHosp.latitude, selectedHosp.longitude]];

      L.polyline(routeCoords, {
        color: "#052E22",
        weight: 11,
        opacity: 0.85,
      }).addTo(group);

      L.polyline(routeCoords, {
        color: "#34D399",
        weight: 6,
        opacity: 1,
        className: "cz-route-animated",
      }).addTo(group);

      routeCoords.forEach((pt) => bounds.extend(pt));
    }

    state.hospital_candidates.forEach((h) => {
      if (h.latitude == null || h.longitude == null) return;
      const pos: [number, number] = [h.latitude, h.longitude];
      const passed = h.status === "REJECTED" && !!selectedHosp && h.eta_minutes < selectedHosp.eta_minutes;
      if (h.selected || passed || h.status === "TRANSFER_TARGET") bounds.extend(pos);

      if (passed) {
        L.polyline([crashPos, pos], {
          color: "#F43F5E",
          weight: 3,
          opacity: 0.85,
          dashArray: "5 6",
        }).addTo(group);
      }

      const marker = L.marker(pos, { icon: createHospitalIcon(h.status), zIndexOffset: h.selected ? 400 : 0 });
      addLabel(marker, esc(h.name), STATUS_ICON[h.status].color, h.latitude > crashPos[0]);
      marker
        .bindPopup(
          `<div style="font-size:12px;line-height:1.45;min-width:210px">
            <div style="font-weight:800;color:${STATUS_ICON[h.status].color}">${esc(h.name)}</div>
            <div style="color:#94A3B8;font-size:11px">${h.tpl_level} · ${h.eta_minutes.toFixed(0)} min drive · ${h.distance_km.toFixed(1)} km</div>
            <div style="font-size:11px;margin-top:4px">CT: ${capability(h.has_ct_scan)} | Blood: ${capability(h.has_blood_bank)} | Neuro: ${capability(h.has_neurosurgery)} | ICU snapshot (simulated): ${h.icu_beds_available ?? "?"}</div>
            <div style="font-size:11px;margin-top:4px">${esc(h.reasons[0]?.message ?? "")}</div>
          </div>`,
        )
        .addTo(group);
    });

    // Room for the search box and road name above, the legend below, and labels at the sides.
    const options: L.FitBoundsOptions = {
      paddingTopLeft: [100, 150],
      paddingBottomRight: [100, 100],
      maxZoom: selectedHosp ? 14 : 11,
    };
    fitRef.current = { bounds, options };
    map.flyToBounds(bounds, { ...options, duration: 0.8 });
  }, [
    state.incident_id,
    state.crash_input,
    state.hospital_candidates,
    state.selected_hospital,
    state.route_polyline,
    state.resolved_road_name,
    state.corridor_id,
    state.incident_active,
  ]);

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    const q = searchText.trim();
    if (!q || busy) return;
    onSearchLocation(q);
  };

  const geoMeta = geoBadgeMeta(state.geo_source);

  return (
    <div
      className={`relative z-0 isolate overflow-hidden rounded-xl border border-[#1F2937] bg-[#111827] ${
        expanded ? "h-[calc(100vh-82px)] min-h-[460px] shrink-0" : "min-h-[300px] flex-1"
      }`}
    >
      {/* Top-Left HUD: Road Name + Live Geo Source Badge */}
      <div className="pointer-events-none absolute left-14 right-3 top-14 z-[1000] flex flex-wrap items-center gap-2">
        <div className="pointer-events-auto flex items-center gap-2 rounded-md border border-[#1F2937] bg-[#090D16]/90 px-3 py-1.5">
          <span className="h-2 w-2 shrink-0 rounded-full bg-rose-500" />
          <span className="truncate text-xs font-bold tracking-wide text-slate-100">
            {state.resolved_road_name ?? state.corridor_id ?? "Nationwide Corridor Map"}
          </span>
        </div>
        <span
          className={`pointer-events-auto rounded-md border px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider ${geoMeta.cls}`}
        >
          {busy ? "DISCOVERING HOSPITALS..." : geoMeta.label}
        </span>
        {tiles === "missing" && (
          <span role="status" className="rounded-md border border-amber-500/50 bg-[#090D16] px-2.5 py-1.5 text-[11px] font-semibold text-amber-200">
            No internet map: rough highway outline only
          </span>
        )}
      </div>

      {/* Top-Right HUD: Location Search Bar */}
      <form
        onSubmit={handleSearch}
        onClick={(e) => e.stopPropagation()}
        className="absolute right-3 top-3 z-[1000] flex items-center gap-1.5 rounded-lg border border-[#1F2937] bg-[#090D16]/95 p-1.5 shadow-xl"
      >
        <input
          type="text"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          placeholder='Search India: "Guindy Chennai", "Bhubaneswar"...'
          className="w-52 bg-transparent px-2 py-0.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none sm:w-64"
        />
        <button
          type="submit"
          disabled={busy || !searchText.trim()}
          className="rounded-md bg-cyan-500 px-2.5 py-1 font-mono text-[11px] font-bold uppercase text-slate-950 transition hover:bg-cyan-400 disabled:opacity-45"
        >
          Go
        </button>
      </form>

      {/* Bottom-left legend: only what is on the map now */}
      {state.incident_active && (
        <ul className="pointer-events-none absolute bottom-3 left-3 z-[1000] flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-[#1F2937] bg-[#090D16]/95 px-3 py-2 text-xs font-semibold text-slate-100 shadow-lg">
          <li className="flex items-center gap-1.5">
            <span className="h-3 w-3 rounded-full border-2 border-rose-100 bg-rose-500" /> Crash
          </li>
          {LEGEND.filter(([status]) => state.hospital_candidates.some((h) => h.status === status)).map(([status, text]) => (
            <li key={status} className="flex items-center gap-1.5">
              <span
                className="flex h-5 min-w-5 items-center justify-center rounded border-2 px-0.5 font-mono text-[9px] font-extrabold"
                style={{ borderColor: STATUS_ICON[status].color, color: STATUS_ICON[status].color }}
              >
                {STATUS_ICON[status].label}
              </span>
              {text}
            </li>
          ))}
          {state.selected_hospital && (
            <li className="flex items-center gap-1.5">
              <span className="h-1.5 w-6 rounded-full bg-emerald-400" />
              {state.geo_source === "STATIC_CORRIDOR_FALLBACK" ? "Direct line, not the road route" : "Route"}
            </li>
          )}
        </ul>
      )}

      <div ref={containerRef} className="cz-map-grid h-full w-full" />
    </div>
  );
}
