import { useEffect, useRef, useState, type CSSProperties } from "react";
import { useLanguage } from "../../context/LanguageContext";
import * as api from "../../services/api";
import { useIsDark } from "../../theme/ThemeProvider";
import type { LocationArea } from "../../types/planning";
import { MAP_COLOURS, coveringArea, labelsThatFit, localityLabels, offlineStyle, onlineStyle, searchRing } from "./mapStyle";

export const ROLE_COLOURS: Record<string, string> = {
  competitors: "#d0603f",
  substitutes: "#b05ab5",
  demand: "#5f86d8",
  complements: "#219b86",
  access: "#a1a1aa",
  suppliers: "#c4922e",
};

/** A street map is tens of megabytes, so it is read once and kept while the app is open. */
const streetMaps = new Map<string, Promise<{ url: string; labels: GeoJSON.FeatureCollection }>>();
function streetMap(name: string) {
  let found = streetMaps.get(name);
  if (!found) {
    found = api.basemapData(name).then((data) => ({
      url: URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" })),
      labels: { ...data, features: data.features.filter((f) => f.properties?.layer === "place") },
    }));
    found.catch(() => streetMaps.delete(name));
    streetMaps.set(name, found);
  }
  return found;
}

/** The searched areas and the places found. Where this computer holds a street map covering
 * every searched area it is drawn from that, with no network requests; otherwise the tiles come
 * from openstreetmap.org, which tells that service which part of the world is being looked at.
 * The table beside it carries the same information for anyone who cannot use a map. */
export default function PlacesMap({ areas, selected, onSelect, onPoint }: { areas: LocationArea[]; selected?: string | null; onSelect?: (id: string) => void; /** Makes the map answer "here": called with the point pressed. */ onPoint?: (lat: number, lon: number) => void }) {
  const { t } = useLanguage();
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [source, setSource] = useState<"loading" | "offline" | "online">("loading");
  const mapRef = useRef<import("maplibre-gl").Map>();
  const [hidden, setHidden] = useState<string[]>([]);
  const isDark = useIsDark();
  const dark = useRef(isDark);
  const restyle = useRef<() => void>();
  const showPlace = useRef<(id: string) => void>();
  const pick = useRef(onSelect);
  pick.current = onSelect;
  const point = useRef(onPoint);
  point.current = onPoint;

  useEffect(() => {
    if (selected) showPlace.current?.(selected);
  }, [selected]);

  useEffect(() => {
    if (dark.current === isDark) return;
    dark.current = isDark;
    restyle.current?.();
  }, [isDark]);

  // The key doubles as the category filter: a hidden kind of place is taken off the map.
  useEffect(() => {
    const map = mapRef.current;
    if (map?.getLayer("places")) map.setFilter("places", ["!", ["in", ["get", "role"], ["literal", hidden]]]);
  }, [hidden]);

  useEffect(() => {
    let map: import("maplibre-gl").Map | undefined;
    let cancelled = false;
    (async () => {
      try {
        const maplibre = await import("maplibre-gl");
        await import("maplibre-gl/dist/maplibre-gl.css");
        if (cancelled || !container.current) return;
        const features = areas.flatMap((a) =>
          [
            ...a.places.map((p) => ({ ...p, role: p.roles[0] ?? "other" })),
            // The nearest ones outside an empty circle are part of the answer too.
            ...(a.beyond ?? []).map((p) => ({ ...p, role: "competitors" })),
          ].map((p) => ({
            type: "Feature" as const,
            geometry: { type: "Point" as const, coordinates: [p.lon, p.lat] },
            properties: { id: p.id, name: p.name || "(unnamed)", role: p.role, kinds: p.categories.join(", ") },
          })),
        );
        const rings = areas.map((a) => ({
          type: "Feature" as const,
          geometry: { type: "Polygon" as const, coordinates: [searchRing(a.profile.area.lon, a.profile.area.lat, a.profile.radius_m)] },
          properties: {},
        }));
        const centres = areas.map((a) => ({
          type: "Feature" as const,
          geometry: { type: "Point" as const, coordinates: [a.profile.area.lon, a.profile.area.lat] },
          properties: { name: a.label },
        }));
        const points = centres.map((c) => c.geometry.coordinates as [number, number]);
        const covered = await api.basemapCoverage().then(
          (c) => coveringArea(c.areas, points),
          () => undefined,
        );
        // With nothing searched yet the map opens on the area held here.
        const start = points[0] ?? (covered && [(covered.bbox[0] + covered.bbox[2]) / 2, (covered.bbox[1] + covered.bbox[3]) / 2] as [number, number]);
        const base = covered ? await streetMap(covered.name).catch(() => undefined) : undefined;
        if (cancelled || !container.current) return;
        setSource(base ? "offline" : "online");
        setHidden([]);
        const style = () => (base ? offlineStyle(base.url, dark.current) : onlineStyle(dark.current));
        // Only the colours change: a whole new style would read the street data again and leave
        // the map blank meanwhile.
        restyle.current = () => {
          for (const { id, paint } of style().layers)
            for (const [name, value] of Object.entries(paint ?? {})) map?.setPaintProperty(id, name, value);
        };
        map = new maplibre.Map({
          container: container.current,
          style: style(),
          center: start,
          zoom: points.length ? 13 : 11.5,
        });
        mapRef.current = map;
        // Names are page elements, so the map needs no downloaded fonts.
        const names: { name: string; at: [number, number]; dy: number; element: HTMLElement }[] = [];
        const label = (text: string, at: [number, number], bold: boolean) => {
          const element = document.createElement("span");
          element.textContent = text;
          element.style.cssText = `font-size:11px;color:var(--map-text);pointer-events:none;text-shadow:0 0 3px var(--map-ground),0 0 2px var(--map-ground);font-weight:${bold ? 700 : 400}`;
          const dy = bold ? 18 : 0;
          new maplibre.Marker({ element, offset: [0, dy] }).setLngLat(at).addTo(map!);
          names.push({ name: text, at, dy, element });
        };
        // Earlier names win: searched areas first, then localities nearest to them.
        const declutter = () => {
          const screen = names.map((n) => {
            const { x, y } = map!.project(n.at);
            return { name: n.name, x, y: y + n.dy };
          });
          labelsThatFit(screen).forEach((fits, i) => {
            names[i].element.style.visibility = fits ? "visible" : "hidden";
          });
        };
        centres.forEach((c) => label(c.properties.name, c.geometry.coordinates as [number, number], true));
        if (base && start) localityLabels(base.labels, start).forEach((l) => label(l.name, l.at, false));
        map.on("moveend", declutter);
        declutter();
        map.addControl(new maplibre.NavigationControl({ showCompass: false }), "top-right");
        const pin = new maplibre.Marker({ color: "#d8a23a" });
        map.on("click", (e) => {
          if (!point.current) return;
          pin.setLngLat(e.lngLat).addTo(map!);
          point.current(e.lngLat.lat, e.lngLat.lng);
        });
        map.on("style.load", () => {
          if (!map) return;
          map.addSource("places", { type: "geojson", data: { type: "FeatureCollection", features } });
          map.addSource("centres", { type: "geojson", data: { type: "FeatureCollection", features: centres } });
          map.addSource("rings", { type: "geojson", data: { type: "FeatureCollection", features: rings } });
          map.addLayer({ id: "rings", type: "fill", source: "rings", paint: { "fill-color": "#d8a23a", "fill-opacity": 0.07 } });
          map.addLayer({ id: "rings-edge", type: "line", source: "rings", paint: { "line-color": "#d8a23a", "line-width": 1.5, "line-dasharray": [3, 2] } });
          map.addLayer({
            id: "places",
            type: "circle",
            source: "places",
            paint: {
              "circle-radius": 7,
              "circle-stroke-width": 1.5,
              "circle-stroke-color": "#fff",
              "circle-color": [
                "match",
                ["get", "role"],
                ...Object.entries(ROLE_COLOURS).flat(),
                "#888",
              ] as never,
            },
          });
          map.addLayer({
            id: "centres",
            type: "circle",
            source: "centres",
            paint: { "circle-radius": 9, "circle-color": "rgba(0,0,0,0)", "circle-stroke-width": 3, "circle-stroke-color": "#e0a93a" },
          });
          const popup = new maplibre.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
          const open = (id: string) => {
            const place = features.find((f) => f.properties.id === id);
            if (!place || !map) return;
            const body = document.createElement("div");
            const title = document.createElement("strong");
            title.textContent = place.properties.name;
            const kinds = document.createElement("div");
            kinds.textContent = place.properties.kinds;
            body.append(title, kinds);
            const at = place.geometry.coordinates as [number, number];
            popup.setLngLat(at).setDOMContent(body).addTo(map);
            if (!map.getBounds().contains(at)) map.easeTo({ center: at });
          };
          showPlace.current = open;
          map.on("click", "places", (e) => {
            const id = e.features?.[0]?.properties?.id;
            if (!id) return;
            open(id);
            pick.current?.(id);
          });
          map.on("mouseenter", "places", () => { map!.getCanvas().style.cursor = "pointer"; });
          map.on("mouseleave", "places", () => { map!.getCanvas().style.cursor = ""; });
          if (areas.length) {
            const all = [
              ...features.map((f) => f.geometry.coordinates as [number, number]),
              ...rings.flatMap((f) => f.geometry.coordinates[0]),
            ];
            const bounds = all.reduce(
              (b, c) => b.extend(c),
              new maplibre.LngLatBounds(all[0], all[0]),
            );
            map.fitBounds(bounds, { padding: 28, maxZoom: 16, duration: 0 });
          }
          declutter();
        });
        map.on("error", () => setFailed("The map could not be drawn completely. The table shows the same results."));
      } catch {
        if (!cancelled) setFailed("The map could not be started. The table shows the same results.");
      }
    })();
    return () => {
      cancelled = true;
      map?.remove();
      restyle.current = undefined;
      showPlace.current = undefined;
      mapRef.current = undefined;
    };
  }, [areas]);

  const { ground, text } = MAP_COLOURS[isDark ? "dark" : "light"];
  return (
    <div className="flex h-full flex-col">
      <div ref={container} style={{ "--map-ground": ground, "--map-text": text } as CSSProperties} role="img" aria-label={t("Map of the searched areas and the places found")} className="min-h-[24rem] w-full flex-1 overflow-hidden" />
      {failed && <p role="status" className="px-4 pt-2 text-forge-1 text-forge-text-secondary">{t(failed)}</p>}
      {areas.length > 0 && <ul className="flex flex-wrap gap-2 px-4 pt-3 text-forge-1 text-forge-text-secondary" aria-label={t("Map key and filter")}>
        {Object.entries(ROLE_COLOURS).map(([role, colour]) => (
          <li key={role}>
            <button
              type="button"
              aria-pressed={!hidden.includes(role)}
              onClick={() => setHidden((h) => (h.includes(role) ? h.filter((r) => r !== role) : [...h, role]))}
              className={`flex min-h-[36px] items-center gap-1 rounded-full border px-3 ${hidden.includes(role) ? "border-forge-text/[.08] opacity-50" : "border-forge-text/[.2]"}`}
            >
              <span aria-hidden className="inline-block h-3 w-3 rounded-full" style={{ background: colour }} />
              <span className="inline-block first-letter:uppercase">{role}</span>
            </button>
          </li>
        ))}
        {areas.map((a) => (
          <li key={a.label}>
            <button type="button" className="flex min-h-[36px] items-center gap-1 rounded-full border border-forge-accent/60 px-3" onClick={() => mapRef.current?.flyTo({ center: [a.profile.area.lon, a.profile.area.lat], zoom: 14 })}>
              <span aria-hidden className="inline-block h-3 w-3 rounded-full border-2 border-forge-accent" />
              {t("Go to")} {a.label}
            </button>
          </li>
        ))}
      </ul>}
      <p className="px-4 pb-3 pt-2 text-forge-1 text-forge-text-tertiary" data-map-source={source}>
        {source === "offline" ? t("Offline street map held on this computer. ") : source === "online" ? t("Tiles are loaded from openstreetmap.org (no offline map covers this area). ") : ""}
        © OpenStreetMap contributors.
      </p>
    </div>
  );
}
