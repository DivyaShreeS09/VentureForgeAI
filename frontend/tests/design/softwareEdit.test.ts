import { describe, expect, it } from "vitest";
import { addComponent, addJourney, addScreen, brokenLinks, duplicateComponent, moveComponent, placeComponent, reachable, removeScreen, updateComponent } from "../../src/components/design/softwareEdit";
import { begin, commit, redo, undo } from "../../src/components/design/history";
import type { SoftwareDoc } from "../../src/types/software";

const empty: SoftwareDoc = { name: "App", platform: "both", start: null, screens: [], journeys: [], navigation: { kind: "none", items: [] } };

function twoScreens() {
  const a = addScreen(empty, "Home");
  const b = addScreen(a.doc, "Details");
  const c = addComponent(b.doc, a.id, "button");
  return { doc: updateComponent(c.doc, a.id, c.id, { target: b.id, text: "Open" }), home: a.id, details: b.id, button: c.id };
}

describe("software design edits", () => {
  it("the first screen becomes the start and links make screens reachable", () => {
    const { doc, home, details } = twoScreens();
    expect(doc.start).toBe(home);
    expect(reachable(doc)).toEqual(new Set([home, details]));
    expect(reachable({ ...doc, screens: doc.screens.map((s) => ({ ...s, components: [] })) })).toEqual(new Set([home]));
  });
  it("removing a screen clears links, menu entries and journeys that used it", () => {
    const { doc, home, details } = twoScreens();
    const withJourney = addJourney({ ...doc, navigation: { kind: "top", items: [{ label: "D", screen: details }] } }, "Open it", [home, details]);
    const out = removeScreen(withJourney, details);
    expect(brokenLinks(out)).toEqual([]);
    expect(out.navigation.items).toEqual([]);
    expect(out.journeys).toEqual([]);
  });
  it("reorders and duplicates components with fresh ids", () => {
    const { doc, home, button } = twoScreens();
    const dup = duplicateComponent(doc, home, button)!;
    expect(dup.id).not.toBe(button);
    const moved = moveComponent(dup.doc, home, dup.id, -1);
    expect(moved.screens[0].components[0].id).toBe(dup.id);
  });
  it("a dropped component lands just before the one it was dropped on", () => {
    const { doc, home, button } = twoScreens();
    const dup = duplicateComponent(doc, home, button)!;
    const ids = (d: typeof doc) => d.screens[0].components.map((c) => c.id);
    expect(ids(placeComponent(dup.doc, home, dup.id, button))).toEqual([dup.id, button]);
    expect(ids(placeComponent(dup.doc, home, button, button))).toEqual([button, dup.id]);
  });
  it("undo and redo walk through committed edits", () => {
    const { doc } = twoScreens();
    const h1 = commit(begin(empty), doc);
    expect(undo(h1).present).toBe(empty);
    expect(redo(undo(h1)).present).toBe(doc);
    expect(undo(begin(empty)).present).toBe(empty);
  });
});
