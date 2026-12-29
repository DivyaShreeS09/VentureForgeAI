import { lazy, Suspense, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import * as api from "../../services/api";
import { ApiError } from "../../services/api";
import { Button } from "../../primitives/Button";
import { useLanguage } from "../../context/LanguageContext";
import { Panel } from "../../primitives/Workspace";
import type { LocationArea,
  AccessibilityNeed,
  Competitor,
  LocationRequest,
  Preferences,
  LocationResult,
  PlaceCategory,
  Role,
  SavedSearchSummary,
  Signals,
} from "../../types/planning";
import { coveringArea } from "./mapStyle";
import { Field, Notice, describeError, inputClass, shortDate } from "./ui";

const PlacesMap = lazy(() => import("./PlacesMap"));

const ROLES: { id: Role; label: string; help: string; defaultWeight: number }[] = [
  { id: "competitors", label: "Competitors", help: "Places that sell what you would sell", defaultWeight: -1 },
  { id: "substitutes", label: "Indirect competitors", help: "Places that could take the same spend", defaultWeight: -0.5 },
  { id: "demand", label: "Where customers are", help: "Colleges, offices, homes, anything that brings your customers", defaultWeight: 1 },
  { id: "complements", label: "Complementary businesses", help: "Places that bring customers to your kind of business", defaultWeight: 0.5 },
  { id: "access", label: "Transport and access", help: "Bus stops, stations, parking", defaultWeight: 0.5 },
  { id: "suppliers", label: "Suppliers", help: "Wholesalers or sources of what you need", defaultWeight: 0.5 },
];

const NEEDS: [AccessibilityNeed, string][] = [
  ["wheelchair", "Wheelchair access"],
  ["accessible_toilet", "Wheelchair-accessible toilet"],
  ["tactile_paving", "Tactile paving"],
];
const NO_PREFERENCES: Preferences = { travel_from: "", max_travel_km: null, max_transport_m: null, accessibility: [] };
const STATUS = { met: "Meets your preference", not_met: "Does not meet your preference", unknown: "Not known from the map" };

/** Distances and needs the person cares about. They are reported beside the evidence and never
 * change the comparison scores. */
function PreferenceFields({ value, onChange }: { value: Preferences; onChange: (p: Preferences) => void }) {
  const { t } = useLanguage();
  const number = (raw: string) => (raw === "" ? null : Number(raw));
  return (
    <details>
      <summary className="min-h-[44px] cursor-pointer py-2 text-forge-2 text-forge-text">{t("Your travel and accessibility preferences")}</summary>
      <p className="text-forge-1 text-forge-text-tertiary">{t("These are your wishes. Each area is checked against them using what is mapped; they do not change the comparison.")}</p>
      <div className="mt-2 space-y-3">
        <Field label={t("A place you travel from (home, a supplier)")}>
          <input className={inputClass} value={value.travel_from} maxLength={150} onChange={(e) => onChange({ ...value, travel_from: e.target.value })} />
        </Field>
        <Field label={t("Furthest you would travel from it (km)")}>
          <input type="number" min={0.1} step="any" className={inputClass} value={value.max_travel_km ?? ""} onChange={(e) => onChange({ ...value, max_travel_km: number(e.target.value) })} />
        </Field>
        <Field label={t("Furthest walk to a bus stop or station (m)")}>
          <input type="number" min={100} max={5000} step={50} className={inputClass} value={value.max_transport_m ?? ""} onChange={(e) => onChange({ ...value, max_transport_m: number(e.target.value) })} />
        </Field>
      </div>
      <fieldset className="mt-2">
        <legend className="text-forge-1 text-forge-text-secondary">{t("Accessibility to look for in mapped places")}</legend>
        {NEEDS.map(([id, label]) => (
          <label key={id} className="mr-4 inline-flex min-h-[44px] items-center gap-2 text-forge-2 text-forge-text-secondary">
            <input type="checkbox" checked={value.accessibility.includes(id)}
              onChange={(e) => onChange({ ...value, accessibility: e.target.checked ? [...value.accessibility, id] : value.accessibility.filter((x) => x !== id) })} />
            {t(label)}
          </label>
        ))}
      </fieldset>
    </details>
  );
}

const RADII = [500, 1000, 1500, 2500, 5000];
const metres = (m: number) => (m >= 1000 ? `${Math.round(m / 100) / 10} km` : `${m} m`);
const EMPTY_SIGNALS: Signals = { competitors: [], substitutes: [], complements: [], demand: [], access: [], suppliers: [] };

function RolePicker({
  role,
  categories,
  selected,
  onChange,
}: {
  role: (typeof ROLES)[number];
  categories: PlaceCategory[];
  selected: string[];
  onChange: (ids: string[]) => void;
}) {
  const { t } = useLanguage();
  const label = (id: string) => categories.find((c) => c.id === id)?.label ?? id;
  return (
    <div>
      <p className="mb-1 text-forge-1 text-forge-text-secondary">{t(role.label)}</p>
      <ul className="flex flex-wrap gap-1">
        {selected.map((id) => (
          <li key={id}>
            <button
              type="button"
              onClick={() => onChange(selected.filter((s) => s !== id))}
              aria-label={`${t("Remove")} ${label(id)}`}
              className="rounded-full border border-forge-text/[.2] px-2 py-1 text-forge-1 text-forge-text"
            >
              {label(id)} ✕
            </button>
          </li>
        ))}
      </ul>
      <select
        aria-label={`${t("Add a kind of place")}: ${t(role.label)}`}
        className={`${inputClass} ${selected.length ? "mt-1" : ""}`}
        title={t(role.help)}
        value=""
        onChange={(e) => e.target.value && onChange([...selected, e.target.value])}
      >
        <option value="">{t("Add a kind of place…")}</option>
        {categories.filter((c) => !selected.includes(c.id)).map((c) => (
          <option key={c.id} value={c.id}>{c.label}</option>
        ))}
      </select>
    </div>
  );
}

export function LocationPanel({ startupId, canWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [categories, setCategories] = useState<PlaceCategory[]>([]);
  const [offlineData, setOfflineData] = useState<{ data_as_of: string | null } | null>(null);
  const [areas, setAreas] = useState<string[]>(["", ""]);
  const [radius, setRadius] = useState(1500);
  const [signals, setSignals] = useState<Signals>(EMPTY_SIGNALS);
  const [weights, setWeights] = useState<Partial<Record<Role, number>>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [preferences, setPreferences] = useState<Preferences>(NO_PREFERENCES);
  const [description, setDescription] = useState("");
  const [result, setResult] = useState<LocationResult | null>(null);
  const [saved, setSaved] = useState<SavedSearchSummary[]>([]);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mapDown, setMapDown] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  // Places the founder pressed on the map while answering the questions, by their name.
  const points = useRef(new Map<string, { lat?: number | null; lon?: number | null }>());
  const touched = useRef(false); // the person has edited the description, even to empty it
  const loadSaved = useCallback(async () => {
    const list = await api.listSavedSearches(startupId);
    setSaved(list);
    return list;
  }, [startupId]);
  useEffect(() => {
    void api.listPlaceCategories(startupId).then((r) => {
      setCategories(r.categories);
      setOfflineData(r.offline_data ?? null);
    }, () => undefined);
    void api.listMemory(startupId).then(
      // A late answer must not replace what the person has already typed.
      async (facts) => {
        const place = facts.find((f) => f.key === "location")?.value ?? "";
        const named = (await api.getGuide(startupId).catch(() => null))?.discovery?.locations ?? [];
        points.current = new Map(named.map((p) => [p.label, p]));
        const wanted = named.length > 1 ? named.map((p) => p.label) : [place || (named[0]?.label ?? "")];
        setAreas((typed) => (typed.some((a) => a.trim()) ? typed : [...wanted, ...typed.slice(wanted.length)]));
        const { signals: suggested, description: idea } = await api.suggestSignals(startupId);
        if (!touched.current) setDescription(idea ?? "");
        setSignals((now) => (Object.values(now).some((x) => x.length) ? now : { ...EMPTY_SIGNALS, ...suggested }));
      },
    ).catch(() => undefined);
  }, [startupId, loadSaved]);

  const request = (radius_m = radius): LocationRequest => ({
    areas: areas.filter((a) => a.trim()).map((a) => {
      const at = points.current.get(a.trim());
      return at?.lat != null && at.lon != null ? { label: a.trim(), lat: at.lat, lon: at.lon } : { label: a.trim(), query: { text: a.trim() } };
    }),
    radius_m,
    signals,
    weights,
    competitor_notes: Object.fromEntries(Object.entries(notes).filter(([, v]) => v.trim())),
    preferences: { ...preferences, max_travel_km: preferences.travel_from.trim() ? preferences.max_travel_km : null },
  });
  const ready = request().areas.length > 0 && Object.values(signals).some((s) => s.length > 0);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setMapDown(false);
    setMessage(null);
    try {
      await action();
    } catch (e) {
      const kind = e instanceof ApiError ? (e.detail as { kind?: string } | null)?.kind : undefined;
      setMapDown(["provider_error", "rate_limited", "offline"].includes(kind ?? ""));
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  }
  const search = (radius_m = radius) => run(async () => setResult(await api.searchLocations(startupId, request(radius_m))));
  const saveSearch = () =>
    run(async () => {
      const view = await api.saveSearch(startupId, name.trim(), request(), saved.find((s) => s.name === name.trim())?.version ?? 0);
      setResult(view.snapshot);
      setMessage(`${t("Saved as version")} ${view.version}.`);
      await loadSaved();
    });
  const suggest = (text: string) =>
    run(async () => {
      const r = await api.suggestSignals(startupId, text);
      if (Object.values(r.signals).every((s) => s.length === 0)) {
        setMessage(t("No place kinds could be suggested from that description. Choose them yourself below."));
      } else setSignals({ ...EMPTY_SIGNALS, ...r.signals });
    });
  const open = (n: string) =>
    run(async () => {
      const s = await api.getSavedSearch(startupId, n);
      setName(n);
      setSignals({ ...EMPTY_SIGNALS, ...s.request.signals });
      setRadius(s.request.radius_m);
      setWeights(s.request.weights);
      setNotes(s.request.competitor_notes);
      setPreferences(s.request.preferences ?? NO_PREFERENCES);
      setAreas(s.request.areas.map((a) => a.query?.text ?? a.label));
      setResult(s.snapshot);
      setMessage(
        s.outdated
          ? `${t("This saved search is")} ${s.age_days} ${t("days old; the map has probably changed. Search again to refresh it.")}`
          : `${t("Showing the results saved on")} ${shortDate(s.saved_at)}.`,
      );
    });

  // What was saved is shown at once, rather than an empty map.
  useEffect(() => {
    let current = true;
    void loadSaved().then((list) => { if (current && list[0] && !touched.current) void open(list[0].name); }, () => undefined);
    return () => { current = false; };
  }, [loadSaved]); // eslint-disable-line react-hooks/exhaustive-deps

  const remove = (n: string) => {
    if (!window.confirm(`${t("Delete the saved search")} “${n}” ${t("and all its versions?")}`)) return;
    void run(async () => {
      await api.deleteSavedSearch(startupId, n);
      setMessage(`${t("Deleted")} “${n}”.`);
      await loadSaved();
    });
  };

  const roleRow = (r: (typeof ROLES)[number]) => (
    <RolePicker key={r.id} role={r} categories={categories} selected={signals[r.id]} onChange={(ids) => setSignals({ ...signals, [r.id]: ids })} />
  );

  return (
    <section aria-labelledby="location-heading" className="space-y-4">
      <h2 id="location-heading" className="sr-only">{t("Market & location")}</h2>

      {canWrite ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void search();
          }}
          className="metal-panel rounded-forge-lg p-4 sm:p-5"
        >
          <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1.2fr)_minmax(0,1fr)_9rem_auto]">
            {roleRow(ROLES[0])}
            {areas.map((a, i) => (
              <Field key={i} label={`${t("Area")} ${i + 1}`} hint={i === 0 ? t("A street, locality or pincode, with the city") : i === 1 ? t("Optional, to compare") : undefined}>
                <input className={inputClass} value={a} placeholder={i === 0 ? t("Pondy Bazaar, T. Nagar, Chennai") : ""} onChange={(e) => setAreas(areas.map((x, j) => (j === i ? e.target.value : x)))} />
              </Field>
            ))}
            <Field label={t("Search radius")}>
              <select className={inputClass} value={radius} onChange={(e) => setRadius(Number(e.target.value))}>
                {[...new Set([...RADII, radius])].sort((a, b) => a - b).map((r) => <option key={r} value={r}>{metres(r)}</option>)}
              </select>
            </Field>
            <Button type="submit" className="md:mt-6" disabled={busy || !ready}>{busy ? t("Searching…") : t("Search the map")}</Button>
          </div>
          {!ready && areas.some((a) => a.trim()) && <p role="status" className="mt-2 text-forge-2 text-forge-notsure">{t("Choose a kind of place to look for, then search.")}</p>}
          <details className="mt-3 border-t border-forge-text/10 pt-1">
            <summary className="min-h-[44px] cursor-pointer py-2 text-forge-2 text-forge-text">{t("More to look for, preferences and saving")}</summary>
            <div className="grid gap-x-8 gap-y-5 pt-2 lg:grid-cols-3">
              <div className="space-y-4">{ROLES.slice(1).map(roleRow)}</div>
              <div className="space-y-3">
                <Field label={t("Your business, in a sentence")} hint={t("Used only to suggest kinds of place, with fixed keywords; edit the choices freely.")}>
                  <input className={inputClass} value={description} onChange={(e) => { touched.current = true; setDescription(e.target.value); }} />
                </Field>
                <Button variant="secondary" type="button" onClick={() => suggest(description)} disabled={busy || description.trim().length < 3}>{t("Suggest kinds of place")}</Button>
                <PreferenceFields value={preferences} onChange={setPreferences} />
                {areas.length < 4 && (
                  <Button variant="ghost" type="button" onClick={() => setAreas([...areas, ""])}>{t("Add an area")}</Button>
                )}
              </div>
              <div className="space-y-3">
                <Field label={t("Name to save under")}>
                  <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} maxLength={80} />
                </Field>
                <Button variant="secondary" type="button" onClick={saveSearch} disabled={busy || !ready || !name.trim()}>{t("Search and save")}</Button>
                <details>
                  <summary className="min-h-[44px] cursor-pointer py-2 text-forge-2 text-forge-text">{t("How much each factor counts in the comparison")}</summary>
                  <div className="mt-2 space-y-3">
                    {ROLES.map((r) => {
                      const w = weights[r.id] ?? r.defaultWeight;
                      return (
                        <label key={r.id} className="block text-forge-1 text-forge-text-secondary">
                          {t(r.label)}: <strong className="text-forge-text">{w > 0 ? `+${w}` : w}</strong>
                          <input type="range" min={-3} max={3} step={0.5} value={w} className="w-full" onChange={(e) => setWeights({ ...weights, [r.id]: Number(e.target.value) })} />
                        </label>
                      );
                    })}
                  </div>
                  <p className="text-forge-1 text-forge-text-tertiary">{t("Negative means fewer is better. Set a factor to 0 to leave it out.")}</p>
                </details>
              </div>
            </div>
          </details>
        </form>
      ) : (
        <Notice>{t("Viewers can open saved searches but cannot run new ones.")}</Notice>
      )}

      {saved.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-forge-1 text-forge-text-secondary">{t("Saved searches")}</p>
          <ul className="flex flex-wrap gap-2">
            {saved.map((s) => (
              <li key={s.name} className="flex items-center">
                <Button variant="secondary" type="button" onClick={() => open(s.name)} disabled={busy}>
                  {s.name} · v{s.version}{s.outdated ? ` · ${t("out of date")}` : ""}
                </Button>
                {canWrite && (
                  <button type="button" className="min-h-[44px] min-w-[44px] rounded-forge-sm text-forge-text-secondary hover:text-forge-text" disabled={busy} onClick={() => remove(s.name)} aria-label={`${t("Delete the saved search")} ${s.name}`}>✕</button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {mapDown && (
        <Panel title={t("What you can do now")}>
          <ul className="list-disc space-y-2 pl-5 text-forge-2 text-forge-text-secondary">
            <li>{t("The public map services are shared by everyone and are busy at times. Nothing you entered is lost.")}</li>
            {radius > 1000 && <li>{t("A smaller area is often answered when a large one is not.")}</li>}
            {saved.length > 0 && <li>{t("A saved search above still opens, with the date of its results.")}</li>}
            <li>{t("Look at the area yourself and note the places you find in Finance or the launch plan")}: {areas.filter((a) => a.trim()).map((a, i) => <span key={a}>{i > 0 && ", "}<a className="text-forge-text underline underline-offset-4" target="_blank" rel="noreferrer" href={`https://www.openstreetmap.org/search?query=${encodeURIComponent(a.trim())}`}>{a.trim()}</a></span>)}</li>
          </ul>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button type="button" disabled={busy || !ready} onClick={() => void search()}>{t("Try again")}</Button>
            {radius > 1000 && <Button variant="secondary" type="button" disabled={busy || !ready} onClick={() => { setRadius(1000); void search(1000); }}>{t("Search within 1 km")}</Button>}
          </div>
        </Panel>
      )}
      {message && <Notice>{message}</Notice>}

      {result ? (
        <Results
          startupId={startupId}
          result={result}
          notes={notes}
          setNotes={setNotes}
          canWrite={canWrite}
          onWiden={canWrite && !busy ? (r) => { setRadius(r); void search(r); } : undefined}
        />
      ) : (
        <StartMap />
      )}

      <details className="text-forge-1 text-forge-text-tertiary">
        <summary className="min-h-[44px] cursor-pointer py-3">{t("Where this information comes from")}</summary>
        <p className="max-w-4xl">
          {offlineData
            ? t("Searches inside southern India are answered from map data on this computer. Elsewhere, the place names and kinds of place are sent to OpenStreetMap services (nothing about you or your venture). Results show what has been listed or mapped, not customers, rent or sales.")
            : t("Searching sends the place names and the kinds of place to OpenStreetMap services (nothing about you or your venture). Results show what has been mapped, not customers, rent or sales.")}
          {offlineData?.data_as_of && ` ${t("Map data on this computer is as of")} ${shortDate(offlineData.data_as_of)}.`}
        </p>
      </details>
    </section>
  );
}

const NO_AREAS: LocationArea[] = [];

/** Before the first search: the street map held on this computer, or a plain frame without one.
 * Online tiles are never requested here, because nobody has asked for a place yet. */
function StartMap() {
  const { t } = useLanguage();
  const [held, setHeld] = useState(false);
  useEffect(() => {
    let current = true;
    void (async () => {
      const coverage = await api.basemapCoverage().catch(() => undefined);
      if (current) setHeld(Boolean(coverage?.areas?.length));
    })();
    return () => { current = false; };
  }, []);
  const hint = <p className="max-w-sm text-forge-3 text-forge-text">{t("Choose what to look for and where, then search. The places found appear here on a map.")}</p>;
  if (!held) return <MapStage>{hint}</MapStage>;
  return (
    <div className="metal-panel relative h-[calc(100dvh-19rem)] min-h-[28rem] overflow-hidden rounded-forge-lg">
      <Suspense fallback={<MapStage>{hint}</MapStage>}><PlacesMap areas={NO_AREAS} /></Suspense>
      <div className="glass-card pointer-events-none absolute left-4 top-4 rounded-forge-md px-5 py-4">{hint}</div>
    </div>
  );
}

/** The frame the map is drawn in, before there is a map: contour rings, so the space reads as one. */
function MapStage({ children }: { children: ReactNode }) {
  return (
    <div className="relative flex h-full min-h-[26rem] flex-col items-center justify-center gap-4 overflow-hidden rounded-forge-lg metal-panel px-6 py-10 text-center">
      <svg aria-hidden="true" viewBox="0 0 800 420" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full" fill="none" stroke="var(--chart-axis)" strokeOpacity="0.2">
        {[60, 110, 165, 225, 290, 360].map((r) => <ellipse key={r} cx="400" cy="210" rx={r * 1.35} ry={r} transform={`rotate(${r / 12} 400 210)`} />)}
        <path d="M0 260C180 210 240 330 420 270S700 190 800 230M150 0c40 140-30 240 60 420M610 0c-50 120 60 260-10 420" />
      </svg>
      <div className="relative flex flex-col items-center gap-4">{children}</div>
    </div>
  );
}

/** Which side of zero an area falls on. The order and the sentence below say the same in words. */
function ScoreBar({ score, limit }: { score: number; limit: number }) {
  const half = `${(Math.abs(score) / limit) * 50}%`;
  return (
    <div aria-hidden="true" className="relative h-2.5 flex-1 rounded-full bg-forge-text/[.08]">
      <div className="absolute inset-y-0 left-1/2 w-px bg-forge-text/30" />
      <div className={`absolute inset-y-0 rounded-full ${score >= 0 ? "left-1/2 bg-[var(--chart-1)]" : "right-1/2 bg-[var(--chart-2)]"}`} style={{ width: half }} />
    </div>
  );
}

/** One business: what it is, how far, where the listing comes from and how sure that is. */
function PlaceCard({ place, selected, onSelect, note, onNote, canWrite }: {
  place: Competitor;
  selected: boolean;
  onSelect: () => void;
  note: string;
  onNote: (text: string) => void;
  canWrite: boolean;
}) {
  const { t } = useLanguage();
  const card = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (selected) card.current?.scrollIntoView?.({ block: "nearest" });
  }, [selected]);
  return (
    <li ref={card} className={`rounded-forge-md border px-4 py-3 ${selected ? "border-forge-accent bg-forge-accent/10" : "border-forge-text/10 hover:border-forge-text/25"}`}>
      <button type="button" aria-pressed={selected} onClick={onSelect} className="flex w-full items-baseline justify-between gap-3 text-left">
        <span className="text-forge-3 font-semibold text-forge-text">{place.name}</span>
        <span className="shrink-0 text-forge-2 font-medium tabular-nums text-forge-accent">{metres(place.distance_m)}</span>
      </button>
      <p className="text-forge-2 text-forge-text-secondary">{place.categories.join(", ")}{place.address && ` · ${place.address}`}</p>
      {place.opening_hours && <p className="text-forge-1 text-forge-text-secondary">{place.opening_hours}</p>}
      <p className="mt-1 text-forge-1 text-forge-text-tertiary">
        <a className="underline underline-offset-4 hover:text-forge-text" href={place.osm_url} target="_blank" rel="noreferrer">{place.source ?? "OpenStreetMap"}</a>
        {place.confidence && ` · ${t(place.confidence)}`}
        {place.matched_by_name && ` · ${t("kind read from its name")}`}
      </p>
      <details className="text-forge-1 text-forge-text-secondary" open={note ? true : undefined}>
        <summary className="cursor-pointer py-1">{t("Your price note")}</summary>
        <input
          aria-label={`${t("Price note for")} ${place.name}`}
          className={inputClass}
          disabled={!canWrite}
          placeholder={t("Price you saw (your note — not from the map)")}
          maxLength={200}
          value={note}
          onChange={(e) => onNote(e.target.value)}
        />
      </details>
    </li>
  );
}

function Results({ startupId, result, notes, setNotes, canWrite, onWiden }: {
  startupId: string;
  result: LocationResult;
  notes: Record<string, string>;
  setNotes: (n: Record<string, string>) => void;
  canWrite: boolean;
  onWiden?: (radius: number) => void;
}) {
  const { t } = useLanguage();
  const [chosen, setChosen] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [showMap, setShowMap] = useState(false);
  // A street map held here is drawn at once. Online tiles would tell another service which
  // area is being looked at, so those wait to be asked for.
  useEffect(() => {
    let current = true;
    void (async () => {
      try {
        const { areas } = await api.basemapCoverage();
        const covered = coveringArea(areas, result.areas.map((a) => [a.profile.area.lon, a.profile.area.lat]));
        if (current && covered) setShowMap(true);
      } catch {
        // The button below still opens the map.
      }
    })();
    return () => { current = false; };
  }, [result]);
  // An explicit choice by the user, saved as their own fact about the venture.
  const choose = (label: string) => api.saveMemory(startupId, "location", label).then(() => setChosen(label), () => setChosen(null));
  const card = (c: Competitor) => (
    <PlaceCard key={c.id} place={c} selected={selected === c.id} onSelect={() => setSelected(c.id)} canWrite={canWrite}
      note={notes[c.id] ?? c.price_note?.text ?? ""} onNote={(text) => setNotes({ ...notes, [c.id]: text })} />
  );
  return (
    <div className="space-y-6" aria-live="polite">
      {result.errors.map((e) => (
        <Notice key={e.area} tone="warn">{e.area}: {e.message}</Notice>
      ))}
      <div className="grid gap-4 lg:h-[calc(100dvh-15rem)] lg:min-h-[34rem] lg:grid-cols-[minmax(20rem,27rem)_minmax(0,1fr)]">
        <div className="metal-panel min-h-0 space-y-4 overflow-y-auto rounded-forge-lg p-4">
          {result.areas.map((a, index) => {
            const radius = a.profile.radius_m;
            const wider = RADII.find((r) => r > radius);
            const kinds = [...new Set([...a.competitors, ...(a.beyond ?? [])].flatMap((c) => c.categories))].join(", ");
            return (
              <details key={a.label} open={index === 0}>
                <summary className="cursor-pointer text-forge-4 font-semibold text-forge-text">{a.label}<span className="block text-forge-2 font-normal text-forge-text-secondary">{t("Mapped competitors")}: {a.profile.roles.competitors?.count ?? 0}</span></summary>
                <p className="mb-3 text-forge-1 text-forge-text-tertiary">
                  {t("Within")} {metres(radius)}{a.resolved.matched && ` ${t("of")} ${a.resolved.matched.split(", ").slice(0, 3).join(", ")}`}
                  {a.resolved.ambiguous && ` (${t("other matches exist")})`}. {(a.profile.roles.competitors?.to_check ?? 0) > 0 && `${a.profile.roles.competitors.to_check} ${t("may no longer exist")}. `}
                  {(a.profile.roles.competitors?.count ?? 0) > a.competitors.length && `${t("The nearest are listed")}: ${a.competitors.length}. `}
                  {t("Nobody has checked these in person.")}
                </p>
                {a.competitors.length > 0 ? <>
                  <ul className="space-y-2">{a.competitors.slice(0, 8).map(card)}</ul>
                  {a.competitors.length > 8 && (
                    <details className="mt-2">
                      <summary className="min-h-[44px] cursor-pointer py-3 text-forge-2 text-forge-text">{t("Show the rest")} ({a.competitors.length - 8})</summary>
                      <ul className="space-y-2">{a.competitors.slice(8).map(card)}</ul>
                    </details>
                  )}
                </> : (
                  <>
                    <p className="text-forge-2 text-forge-text-secondary">{t("None are listed inside this circle. That does not prove there are none.")}</p>
                    {!!a.beyond?.length && (
                      <>
                        <h3 className="mb-2 mt-4 text-forge-2 font-semibold text-forge-text">{t("Nearest outside it")}</h3>
                        <ul className="space-y-2">{a.beyond.map(card)}</ul>
                      </>
                    )}
                  </>
                )}
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  {onWiden && wider && <Button variant="secondary" type="button" onClick={() => onWiden(wider)}>{t("Search within")} {metres(wider)}</Button>}
                  <a className="inline-flex min-h-[44px] items-center px-2 text-forge-1 text-forge-text underline underline-offset-4" target="_blank" rel="noreferrer"
                    href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${kinds} near ${a.label}`.trim())}`}>{t("Check on Google Maps")}</a>
                  {canWrite && (
                    <button type="button" aria-pressed={chosen === a.label} onClick={() => void choose(a.label)} className="min-h-[44px] px-2 text-forge-1 text-forge-text underline underline-offset-4">
                      {chosen === a.label ? t("Saved as your venture's location") : t("Use as my venture's location")}
                    </button>
                  )}
                </div>
              </details>
            );
          })}
        </div>
        <div className="metal-panel min-h-[28rem] overflow-hidden rounded-forge-lg">
          {showMap ? (
            <Suspense fallback={<p className="p-6 text-forge-text-tertiary">{t("Loading the map…")}</p>}>
              <PlacesMap areas={result.areas} selected={selected} onSelect={setSelected} />
            </Suspense>
          ) : (
            <MapStage>
              <p className="max-w-md text-forge-2 text-forge-text-secondary">{t("No street map of this area is held on this computer.")}</p>
              <Button variant="secondary" type="button" onClick={() => setShowMap(true)}>{t("Show the map (pictures from openstreetmap.org)")}</Button>
            </MapStage>
          )}
        </div>
      </div>

      {[...new Set(result.areas.flatMap((a) => a.profile.warnings.map((w) => (result.areas.length > 1 ? `${a.label}: ${w}` : w))))].map((w) => (
        <Notice key={w} tone="warn">{w}</Notice>
      ))}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-forge-1">
          <caption className="mb-1 text-left text-forge-2 text-forge-text">{t("What is mapped in each area")}</caption>
          <thead>
            <tr className="text-forge-text-tertiary">
              <th scope="col" className="py-1 pr-3">{t("Area")}</th>
              {Object.keys(result.areas[0]?.profile.roles ?? {}).map((r) => (
                <th key={r} scope="col" className="py-1 pr-3">{t(ROLES.find((x) => x.id === r)?.label ?? r)}</th>
              ))}
              <th scope="col" className="py-1 pr-3">{t("Map data from")}</th>
            </tr>
          </thead>
          <tbody>
            {result.areas.map((a) => (
              <tr key={a.label} className="border-t border-forge-text/[.08] align-top">
                <th scope="row" className="py-1 pr-3 font-normal">
                  {a.label}
                  {a.resolved.matched && <span className="block text-forge-text-tertiary">{a.resolved.matched.slice(0, 60)}{a.resolved.ambiguous ? ` (${t("other matches exist")})` : ""}</span>}
                </th>
                {Object.entries(a.profile.roles).map(([r, v]) => (
                  <td key={r} className="py-1 pr-3">
                    {v.count}
                    <span aria-hidden="true" className="mt-1 block h-1 rounded-full bg-[var(--chart-1)]" style={{ width: `${Math.max(4, (v.count / Math.max(1, ...result.areas.map((x) => x.profile.roles[r]?.count ?? 0))) * 100)}%` }} />
                    {r === "competitors" && v.nearest && <span className="block whitespace-nowrap text-forge-text-tertiary">{t("nearest")} {v.nearest.distance_m} m</span>}
                  </td>
                ))}
                <td className="py-1 pr-3 text-forge-text-tertiary">
                  {a.profile.freshness.data_as_of ? shortDate(a.profile.freshness.data_as_of) : t("date not given")}
                  {a.profile.freshness.stale ? ` · ${t("saved copy")}` : ""}
                  {a.profile.freshness.truncated ? ` · ${t("hit the size limit")}` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {result.areas.some((a) => a.preferences?.length) && (
        <div>
          <p className="text-forge-2 text-forge-text">{t("Your preferences, checked against the map")}</p>
          <ul className="mt-1 space-y-2 text-forge-1 text-forge-text-secondary">
            {result.areas.map((a) => (
              <li key={a.label}>
                <strong className="text-forge-text">{a.label}</strong>
                <ul className="pl-4">
                  {a.preferences?.map((p) => <li key={p.preference}>{p.preference}: <strong className="text-forge-text">{t(STATUS[p.status])}</strong>. {p.evidence}</li>)}
                </ul>
              </li>
            ))}
          </ul>
          <p className="text-forge-1 text-forge-text-tertiary">{t("Distances are in a straight line from each area's centre. Nothing here confirms that a place is accessible; visit to check.")}</p>
        </div>
      )}

      {result.comparison.areas.length > 1 && (
        <Panel title={t("Comparison on your chosen factors")}>
          <ol className="space-y-3 text-forge-1 text-forge-text-secondary">
            {result.comparison.areas.map((c) => (
              <li key={c.label}>
                <div className="flex items-center gap-3">
                  <strong className="w-40 shrink-0 text-balance text-forge-text">{c.rank}. {c.label}</strong>
                  <ScoreBar score={c.score} limit={Math.max(...result.comparison.areas.map((x) => Math.abs(x.score)), 0.01)} />
                </div>
                <p className="mt-0.5 pl-0 sm:pl-[10.75rem]">{c.explanation}</p>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-forge-1 text-forge-text-tertiary">{result.comparison.method}</p>
        </Panel>
      )}

      <ul className="list-disc pl-5 text-forge-1 text-forge-text-tertiary">
        {result.limitations.map((l) => <li key={l}>{l}</li>)}
        <li>{result.attribution}</li>
      </ul>
    </div>
  );
}
