import { describe, expect, it } from "vitest";
import cases from "./geometry-cases.json";
import { collides, insideRoom, corners, polygonsOverlap, problemIds } from "../../src/components/design/geometry";
import {
  addAsset, commit, duplicateObject, moveObject, moveOpening, redo, removeObject, replaceAsset, resizeObject, rotateObject,
  reshapeObject, snap, startHistory, undo,
} from "../../src/components/design/edit";
import type { CatalogueAsset, Scene, SceneObject } from "../../src/types/design";

const obj = (over: Partial<SceneObject>): SceneObject => ({
  id: "a", asset: "table_2", label: "Table", x: 1, z: 1, elevation: 0, rotation: 0, w: 1, d: 1, h: 0.75,
  color: "#aaaaaa", material: "wood", cost: null, procurement_item: null, user_edited: false, solid: true, recolor: false,
  ...over,
});
const scene = (objects: SceneObject[] = []): Scene => ({
  room: { width: 6, depth: 5, height: 3, floor_color: "#888888", wall_color: "#eeeeee", floor_finish: "plain" },
  objects, openings: [], zones: [], min_aisle: 0.8, venue: "generic",
});
const chair: CatalogueAsset = { id: "chair", label: "Chair", kind: "seat", w: 0.45, d: 0.45, h: 0.9, elevation: 0, color: "#3d6b8e", material: "fabric" };

describe("footprint maths agrees with the server's shared cases", () => {
  it.each(cases.overlap)("$name", (c) => {
    expect(polygonsOverlap(corners(c.a), corners(c.b))).toBe(c.overlap);
  });
  it.each(cases.inside)("$name", (c) => {
    expect(insideRoom(c.o, cases.room)).toBe(c.inside);
  });
});

describe("editing", () => {
  it("snaps to the grid and marks the object as the person's own", () => {
    expect(snap(1.234)).toBeCloseTo(1.2);
    const moved = moveObject(scene([obj({})]), "a", 2.04, 3.06);
    expect(moved.objects[0]).toMatchObject({ x: 2, z: 3.1, user_edited: true });
  });
  it("keeps rotation within 0-359 and clamps sizes", () => {
    expect(rotateObject(scene([obj({})]), "a", -90).objects[0].rotation).toBe(270);
    const r = resizeObject(scene([obj({})]), "a", { w: 999, d: -3 }).objects[0];
    expect([r.w, r.d]).toEqual([60, 0.02]);
  });
  it("flags objects outside the room and overlapping objects", () => {
    const s = scene([obj({ id: "a" }), obj({ id: "b", x: 1.4 }), obj({ id: "c", x: 9 })]);
    expect([...problemIds(s)].sort()).toEqual(["a", "b", "c"]);
    expect(collides(s.objects[0], s.objects[1])).toBe(true);
  });
  it("an object on a counter (higher elevation) is not a collision", () => {
    const s = scene([obj({ id: "a", h: 0.9 }), obj({ id: "b", elevation: 0.9, h: 0.4 })]);
    expect(problemIds(s).size).toBe(0);
  });
  it("places new and duplicated objects in free space without overlap", () => {
    let s = scene([obj({ x: 3, z: 2.5 })]);
    const added = addAsset(s, chair);
    s = added.scene;
    expect(problemIds(s).size).toBe(0);
    const copy = duplicateObject(s, added.id)!;
    expect(copy.id).not.toBe(added.id);
    expect(problemIds(copy.scene).size).toBe(0);
    expect(removeObject(copy.scene, copy.id).objects).toHaveLength(2);
  });
  it("undo and redo walk through the history and a new edit drops the redo branch", () => {
    let h = startHistory(scene([obj({})]));
    h = commit(h, moveObject(h.present, "a", 2, 2));
    h = commit(h, moveObject(h.present, "a", 3, 3));
    expect(undo(h).present.objects[0].x).toBe(2);
    expect(redo(undo(undo(h))).present.objects[0].x).toBe(2);
    const branched = commit(undo(h), moveObject(undo(h).present, "a", 4, 4));
    expect(branched.future).toHaveLength(0);
    expect(undo(startHistory(scene())).past).toHaveLength(0);
  });
});

describe("dragging the handles", () => {
  it("resizes about the centre, in the object's own frame, never below 10 cm", () => {
    const resized = reshapeObject(scene([obj({ x: 2, z: 2 })]), "a", "resize", 3.2, 2.6);
    expect(resized.objects[0]).toMatchObject({ x: 2, z: 2, w: 2.4, d: 1.2 });
    // Turned a quarter turn, the pointer's x offset now widens the depth.
    const turned = reshapeObject(scene([obj({ x: 2, z: 2, rotation: 90 })]), "a", "resize", 3.2, 2.6);
    expect(turned.objects[0].w).toBeCloseTo(1.2);
    expect(turned.objects[0].d).toBeCloseTo(2.4);
    expect(reshapeObject(scene([obj({ x: 2, z: 2 })]), "a", "resize", 2, 2).objects[0]).toMatchObject({ w: 0.1, d: 0.1 });
  });
  it("turns so the back handle faces the pointer, in 5 degree steps", () => {
    const at = (x: number, z: number) => reshapeObject(scene([obj({ x: 2, z: 2 })]), "a", "rotate", x, z).objects[0].rotation;
    expect(at(2, 1)).toBe(0); // pointer straight behind the object: unturned
    expect(at(3, 2)).toBe(90);
    expect(at(2, 3)).toBe(180);
    expect(at(1, 2)).toBe(270);
    expect(at(3, 1.1) % 5).toBe(0);
  });
});

describe("snapping and replacing", () => {
  it.each([[0.05, 2.05, 3.05], [0.25, 2, 3], [0.5, 2, 3], [0, 2.04, 3.06]])("snaps to a %s m grid", (step, x, z) => {
    expect(moveObject(scene([obj({})]), "a", 2.04, 3.06, step).objects[0]).toMatchObject({ x, z });
  });
  it("keeps place, turn and price when an object is replaced, and takes the new size", () => {
    const priced = obj({ x: 2, z: 3, rotation: 90, cost: { amount: 500, source: "quote" }, procurement_item: "tables", recolor: true });
    const armchair: CatalogueAsset = { ...chair, id: "armchair", label: "Armchair", w: 0.85, d: 0.77, h: 1 };
    const next = replaceAsset(scene([priced]), "a", armchair).objects[0];
    expect(next).toMatchObject({ asset: "armchair", label: "Armchair", x: 2, z: 3, rotation: 90, w: 0.85, d: 0.77, h: 1, recolor: false, user_edited: true });
    expect(next.cost).toEqual({ amount: 500, source: "quote" });
    expect(next.procurement_item).toBe("tables");
  });
});

describe("sliding a door or window", () => {
  const door = { id: "d", kind: "door" as const, wall: "south" as const, offset: 2, width: 1, height: 2.1, sill: 0 };
  it("follows the pointer in 5 cm steps and stays on its wall", () => {
    const at = (offset: number) => moveOpening({ ...scene(), openings: [door] }, "d", offset).openings[0].offset;
    expect(at(1.52)).toBe(1.5);
    expect(at(-3)).toBe(0.5);
    expect(at(99)).toBe(scene().room.width - 0.5);
  });
});

describe("things standing on furniture", () => {
  const counter = obj({ id: "c", x: 2, z: 1, w: 2, d: 0.6, h: 0.9 });
  const machine = obj({ id: "m", x: 2.5, z: 1, w: 0.4, d: 0.4, h: 0.5, elevation: 0.9 });
  const lamp = obj({ id: "l", x: 2.5, z: 1, w: 0.2, d: 0.2, h: 0.2, elevation: 2.5 });
  const start = scene([counter, machine, lamp]);
  it("move, turn and rise with it; things above it stay put", () => {
    expect(moveObject(start, "c", 3, 2).objects[1]).toMatchObject({ x: 3.5, z: 2 });
    expect(rotateObject(start, "c", 90).objects[1]).toMatchObject({ x: 2, z: 1.5, rotation: 90 });
    expect(resizeObject(start, "c", { h: 1.1 }).objects[1].elevation).toBeCloseTo(1.1);
    expect(moveObject(start, "c", 3, 2).objects[2]).toEqual(lamp);
  });
  it("can still be moved on their own", () => {
    expect(moveObject(start, "m", 1.5, 1).objects[0]).toEqual(counter);
  });
});
