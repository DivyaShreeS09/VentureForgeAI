import type { StyleSpecification } from "maplibre-gl";
import type { BasemapArea } from "../../services/api";

const OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

/** Map colours for each theme. `text` and `ground` also colour the place names. */
export const MAP_COLOURS = {
  light: { ground: "#f0eff7", water: "#c3d4ee", park: "#d3e0c4", minor: "#ffffff", major: "#eec676", rail: "#96918a", text: "#1c1a16" },
  dark: { ground: "#0e0e10", water: "#1a2a33", park: "#18231a", minor: "#302f33", major: "#a87c2c", rail: "#5c5852", text: "#f1ece0" },
};

/** The offline area containing every point, or undefined if any point falls outside. */
export function coveringArea(areas: BasemapArea[], points: [number, number][]): BasemapArea | undefined {
  return areas.find(({ bbox: [w, s, e, n] }) =>
    points.every(([lon, lat]) => lon >= w && lon <= e && lat >= s && lat <= n),
  );
}

export function onlineStyle(dark: boolean): StyleSpecification {
  return {
    version: 8,
    sources: { osm: { type: "raster", tiles: [OSM_TILES], tileSize: 256, maxzoom: 19, attribution: "© OpenStreetMap contributors" } },
    layers: [{ id: "osm", type: "raster", source: "osm", paint: { "raster-brightness-max": dark ? 0.7 : 1, "raster-saturation": dark ? -0.4 : 0 } }],
  };
}

/** Drawn from data held on this computer: no tiles, fonts or sprites are requested. The data is
 * given by address, so the map reads it in its worker; passed inline, a city freezes the page. */
export function offlineStyle(data: string, dark: boolean): StyleSpecification {
  const colour = MAP_COLOURS[dark ? "dark" : "light"];
  const only = (layer: string) => ["==", ["get", "layer"], layer] as never;
  const fill = (id: string, paint: string) => ({ id, type: "fill" as const, source: "base", filter: only(id), paint: { "fill-color": paint } });
  const line = (id: string, paint: string, width: number, minzoom = 0) => ({ id: `${id}-line`, type: "line" as const, source: "base", filter: only(id), minzoom, paint: { "line-color": paint, "line-width": width } });
  return {
    version: 8,
    sources: { base: { type: "geojson", data, attribution: "© OpenStreetMap contributors" } },
    layers: [
      { id: "ground", type: "background", paint: { "background-color": colour.ground } },
      fill("water", colour.water),
      fill("park", colour.park),
      line("river", colour.water, 2),
      line("minor", colour.minor, 1.5, 12),
      line("major", colour.major, 2.5),
      line("rail", colour.rail, 1),
    ],
  };
}

/** Which names fit on screen without covering an earlier one; widths are estimated. */
export function labelsThatFit(labels: { name: string; x: number; y: number }[]): boolean[] {
  const kept: { x: number; y: number; half: number }[] = [];
  return labels.map(({ name, x, y }) => {
    const half = name.length * 3 + 4;
    const fits = kept.every((k) => Math.abs(k.x - x) >= k.half + half || Math.abs(k.y - y) >= 15);
    if (fits) kept.push({ x, y, half });
    return fits;
  });
}

/** Locality names near a point, nearest first, for labelling the offline map. */
export function localityLabels(data: GeoJSON.FeatureCollection, centre: [number, number], limit = 25): { name: string; at: [number, number] }[] {
  return data.features
    .filter((f) => f.properties?.layer === "place" && f.geometry.type === "Point")
    .map((f) => ({ name: String(f.properties?.name), at: (f.geometry as GeoJSON.Point).coordinates as [number, number] }))
    .sort((a, b) => Math.hypot(a.at[0] - centre[0], a.at[1] - centre[1]) - Math.hypot(b.at[0] - centre[0], b.at[1] - centre[1]))
    .slice(0, limit);
}

/** A ring `radius` metres around a point, so the searched area can be seen on the map. */
export function searchRing(lon: number, lat: number, radius: number): [number, number][] {
  const north = radius / 111_320;
  const east = north / Math.cos((lat * Math.PI) / 180);
  return Array.from({ length: 73 }, (_, i) => {
    const angle = (i / 72) * 2 * Math.PI;
    return [lon + east * Math.cos(angle), lat + north * Math.sin(angle)];
  });
}
