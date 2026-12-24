import L from "leaflet";
import { maplibreGL } from "@maplibre/maplibre-gl-leaflet";
import { setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";

setWorkerUrl(workerUrl);

// OpenFreeMap: free public tiles, no API key, commercial use allowed, attribution required.
// Terms: https://openfreemap.org/tos/
const STYLE_URL = "https://tiles.openfreemap.org/styles/dark";
const STYLE_TIMEOUT_MS = 8000;

const LABEL_COLORS: Record<string, string> = {
  place_city: "#F1F5F9",
  place_city_large: "#F1F5F9",
  place_town: "#CBD5E1",
  place_village: "#94A3B8",
  place_suburb: "#94A3B8",
  place_other: "#7C8BA1",
  highway_name_other: "#8FA3BF",
  highway_name_motorway: "#FCD34D",
  water_name: "#5B86B8",
};
const LABEL_SIZES: Record<string, number> = {
  place_city: 15,
  place_city_large: 17,
  place_town: 13,
  place_village: 11,
  place_suburb: 11,
  highway_name_motorway: 12,
};
const HIGHWAY = "#B08D3E";
// National highways in India are mostly tagged as trunk roads, so they get the highway color too.
const roadColor = (other: string) => ["match", ["get", "class"], "trunk", HIGHWAY, other];
const PAINT: Record<string, Record<string, unknown>> = {
  background: { "background-color": "#0D1626" },
  water: { "fill-color": "#17304F" },
  waterway: { "line-color": "#17304F" },
  landuse_residential: { "fill-color": "#15213A", "fill-opacity": 0.6 },
  landuse_park: { "fill-color": "#10261F" },
  building: { "fill-color": "#17233A", "fill-outline-color": "#22304A" },
  highway_path: { "line-color": "#22304A" },
  highway_minor: { "line-color": "#26364F" },
  highway_major_casing: { "line-color": "#0D1626" },
  highway_major_inner: { "line-color": roadColor("#4F6485") },
  highway_major_subtle: { "line-color": roadColor("#435675") },
  highway_motorway_casing: { "line-color": "#0D1626" },
  highway_motorway_inner: { "line-color": HIGHWAY },
  highway_motorway_subtle: { "line-color": HIGHWAY },
};

/** The stock dark style is close to black on black. Same data, with roads and place names bright enough to read. */
function readable(style: StyleSpecification): StyleSpecification {
  const layers = style.layers
    .filter((layer) => layer.id !== "landcover_wood")
    .map((layer) => {
      const next = { ...layer } as {
        id: string;
        filter?: unknown;
        paint?: object;
        layout?: Record<string, unknown>;
      };
      if (PAINT[next.id]) next.paint = { ...next.paint, ...PAINT[next.id] };
      const color = LABEL_COLORS[next.id];
      if (color) next.paint = { ...next.paint, "text-color": color, "text-halo-color": "#0A101C", "text-halo-width": 1.6 };
      const size = LABEL_SIZES[next.id];
      if (size) next.layout = { ...next.layout, "text-size": size };
      // The town dots need an icon this style does not ship.
      if (next.layout && "icon-image" in next.layout) {
        const { "icon-image": _icon, ...rest } = next.layout;
        next.layout = rest;
      }
      if (next.id === "highway_name_motorway") next.filter = ["match", ["get", "class"], ["motorway", "trunk"], true, false];
      return next;
    });
  return { ...style, layers } as StyleSpecification;
}

/** Adds the basemap under the markers. Rejects if the style cannot be fetched or WebGL is missing. */
export async function addBasemap(map: L.Map, signal: AbortSignal, onTiles: (ok: boolean) => void): Promise<L.Layer> {
  const res = await fetch(STYLE_URL, { signal: AbortSignal.any([signal, AbortSignal.timeout(STYLE_TIMEOUT_MS)]) });
  if (!res.ok) throw new Error(`Map style: HTTP ${res.status}`);
  const style = readable((await res.json()) as StyleSpecification);
  signal.throwIfAborted();
  const layer = maplibreGL({ style, attributionControl: false, interactive: false });
  layer.addTo(map);
  const gl = layer.getMaplibreMap();
  gl.on("error", (e) => {
    if ("sourceId" in e) onTiles(false);
  });
  gl.on("sourcedata", (e) => {
    if (e.tile) onTiles(true);
  });
  return layer;
}
