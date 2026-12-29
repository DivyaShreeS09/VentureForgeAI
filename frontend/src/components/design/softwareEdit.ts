import type { ComponentType, Screen, SoftwareDoc, UiComponent } from "../../types/software";

/** Pure edits of an app design, so every change can be undone and checked by tests. */

function nextId(doc: SoftwareDoc, stem: string): string {
  const taken = new Set([...doc.screens.map((s) => s.id), ...doc.screens.flatMap((s) => s.components.map((c) => c.id)), ...doc.journeys.map((j) => j.id)]);
  let n = 1;
  while (taken.has(`${stem}-${n}`)) n++;
  return `${stem}-${n}`;
}

const DEFAULTS: Record<ComponentType, Partial<UiComponent>> = {
  heading: { text: "Heading" },
  text: { text: "Some text" },
  button: { text: "Button" },
  input: { text: "Label", placeholder: "Type here" },
  image: { text: "Describe the picture" },
  list: { text: "List", items: ["First", "Second", "Third"] },
  card: { text: "Card title" },
  table: { text: "Table", items: ["Name", "Status", "Date"] },
  form: { text: "Form" },
  tabs: { items: ["One", "Two"] },
  navbar: { text: "Brand", items: ["Home", "About"] },
  sidebar: { items: ["Overview", "Settings"] },
  dialog: { text: "Are you sure?", items: ["Cancel", "OK"] },
  stat: { text: "Waiting now", items: ["6 people"] },
};

export function addScreen(doc: SoftwareDoc, name: string): { doc: SoftwareDoc; id: string } {
  const id = nextId(doc, "screen");
  const route = "/" + name.toLowerCase().replace(/[^a-z0-9 ]/g, "").trim().replace(/\s+/g, "-");
  const screen: Screen = { id, name, route, components: [] };
  return { doc: { ...doc, start: doc.start ?? id, screens: [...doc.screens, screen] }, id };
}

export function removeScreen(doc: SoftwareDoc, id: string): SoftwareDoc {
  const screens = doc.screens.filter((s) => s.id !== id).map((s) => ({ ...s, components: s.components.map((c) => (c.target === id ? { ...c, target: null } : c)) }));
  return {
    ...doc,
    screens,
    start: doc.start === id ? (screens[0]?.id ?? null) : doc.start,
    navigation: { ...doc.navigation, items: doc.navigation.items.filter((i) => i.screen !== id) },
    journeys: doc.journeys.filter((j) => !j.steps.includes(id)),
  };
}

export const mapScreen = (doc: SoftwareDoc, id: string, f: (s: Screen) => Screen): SoftwareDoc => ({ ...doc, screens: doc.screens.map((s) => (s.id === id ? f(s) : s)) });

export function addComponent(doc: SoftwareDoc, screen: string, type: ComponentType): { doc: SoftwareDoc; id: string } {
  const id = nextId(doc, "c");
  const made: UiComponent = { id, type, text: "", placeholder: "", items: [], target: null, width: "full", style: "primary", required: false, ...DEFAULTS[type] };
  return { doc: mapScreen(doc, screen, (s) => ({ ...s, components: [...s.components, made] })), id };
}

export const updateComponent = (doc: SoftwareDoc, screen: string, id: string, change: Partial<UiComponent>): SoftwareDoc =>
  mapScreen(doc, screen, (s) => ({ ...s, components: s.components.map((c) => (c.id === id ? { ...c, ...change } : c)) }));

export const removeComponent = (doc: SoftwareDoc, screen: string, id: string): SoftwareDoc =>
  mapScreen(doc, screen, (s) => ({ ...s, components: s.components.filter((c) => c.id !== id) }));

export function moveComponent(doc: SoftwareDoc, screen: string, id: string, by: -1 | 1): SoftwareDoc {
  return mapScreen(doc, screen, (s) => {
    const i = s.components.findIndex((c) => c.id === id);
    const j = i + by;
    if (i < 0 || j < 0 || j >= s.components.length) return s;
    const list = [...s.components];
    [list[i], list[j]] = [list[j], list[i]];
    return { ...s, components: list };
  });
}

/** Puts a component just before another one: where it was dropped. */
export function placeComponent(doc: SoftwareDoc, screen: string, id: string, before: string): SoftwareDoc {
  return mapScreen(doc, screen, (s) => {
    const moved = s.components.find((c) => c.id === id);
    if (!moved || id === before) return s;
    return { ...s, components: s.components.filter((c) => c.id !== id).flatMap((c) => (c.id === before ? [moved, c] : [c])) };
  });
}

export function duplicateComponent(doc: SoftwareDoc, screen: string, id: string): { doc: SoftwareDoc; id: string } | null {
  const source = doc.screens.find((s) => s.id === screen)?.components.find((c) => c.id === id);
  if (!source) return null;
  const copyId = nextId(doc, "c");
  return { doc: mapScreen(doc, screen, (s) => ({ ...s, components: s.components.flatMap((c) => (c.id === id ? [c, { ...source, id: copyId }] : [c])) })), id: copyId };
}

export function addJourney(doc: SoftwareDoc, name: string, steps: string[]): SoftwareDoc {
  return { ...doc, journeys: [...doc.journeys, { id: nextId(doc, "journey"), name, steps }] };
}

/** Which screens a person can reach from the start by tapping links or the menu. */
export function reachable(doc: SoftwareDoc): Set<string> {
  const known = new Map(doc.screens.map((s) => [s.id, s]));
  const nav = doc.navigation.kind === "none" ? [] : doc.navigation.items.map((i) => i.screen);
  const start = doc.start && known.has(doc.start) ? doc.start : doc.screens[0]?.id;
  const seen = new Set<string>(start ? [start] : []);
  const queue = start ? [start] : [];
  while (queue.length) {
    const here = known.get(queue.pop()!)!;
    for (const next of [...here.components.flatMap((c) => (c.target ? [c.target] : [])), ...nav]) {
      if (known.has(next) && !seen.has(next)) {
        seen.add(next);
        queue.push(next);
      }
    }
  }
  return seen;
}

export function brokenLinks(doc: SoftwareDoc): string[] {
  const ids = new Set(doc.screens.map((s) => s.id));
  return doc.screens.flatMap((s) => s.components.filter((c) => c.target && !ids.has(c.target)).map((c) => `${s.name}: ${c.type}`));
}
