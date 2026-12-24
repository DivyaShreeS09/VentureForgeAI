import type { CatalogueAsset, Scene, SceneObject } from "../../types/design";
import { insideRoom, problemIds } from "./geometry";

export const GRID = 0.1;
export const snap = (v: number, step = GRID) => Math.round(v / step) * step;
const r2 = (v: number) => Math.round(v * 100) / 100;

/** Whether `item` stands on `base`, as a coffee machine does on a counter. */
function standsOn(item: SceneObject, base: SceneObject): boolean {
  if (item.elevation < 0.2 || Math.abs(item.elevation - (base.elevation + base.h)) > 0.06) return false;
  const a = (base.rotation * Math.PI) / 180;
  const dx = item.x - base.x;
  const dz = item.z - base.z;
  return Math.abs(dx * Math.cos(a) + dz * Math.sin(a)) <= base.w / 2 && Math.abs(dz * Math.cos(a) - dx * Math.sin(a)) <= base.d / 2;
}

/** Changes one object; whatever stands on it moves, turns and rises with it. */
function patch(scene: Scene, id: string, change: Partial<SceneObject>): Scene {
  const from = scene.objects.find((o) => o.id === id);
  if (!from) return scene;
  const to = { ...from, ...change, user_edited: true };
  const turned = to.rotation - from.rotation;
  const a = (turned * Math.PI) / 180;
  const carried = (o: SceneObject): SceneObject => {
    const dx = o.x - from.x;
    const dz = o.z - from.z;
    return {
      ...o,
      x: r2(to.x + dx * Math.cos(a) - dz * Math.sin(a)),
      z: r2(to.z + dx * Math.sin(a) + dz * Math.cos(a)),
      rotation: (((o.rotation + turned) % 360) + 360) % 360,
      elevation: r2(o.elevation + to.elevation + to.h - from.elevation - from.h),
      user_edited: true,
    };
  };
  return { ...scene, objects: scene.objects.map((o) => (o.id === id ? to : standsOn(o, from) ? carried(o) : o)) };
}

/** `snapping` is a grid size in metres, `true` for the default grid, or `false`/0 for none. */
export function moveObject(scene: Scene, id: string, x: number, z: number, snapping: boolean | number = true): Scene {
  const o = scene.objects.find((q) => q.id === id);
  if (!o) return scene;
  const step = snapping === true ? GRID : snapping || 0;
  const nx = step ? snap(x, step) : x;
  const nz = step ? snap(z, step) : z;
  // Its centre stays in the room, so a drag towards the horizon cannot lose it.
  const within = (v: number, size: number) => Math.min(size, Math.max(0, r2(v)));
  return patch(scene, id, { x: within(nx, scene.room.width), z: within(nz, scene.room.depth) });
}

export const rotateObject = (scene: Scene, id: string, degrees: number): Scene =>
  patch(scene, id, { rotation: ((Math.round(degrees) % 360) + 360) % 360 });

export function resizeObject(scene: Scene, id: string, size: Partial<Pick<SceneObject, "w" | "d" | "h">>): Scene {
  const clean: Partial<SceneObject> = {};
  for (const k of ["w", "d", "h"] as const) {
    const v = size[k];
    if (v !== undefined && Number.isFinite(v)) clean[k] = Math.min(60, Math.max(0.02, r2(v)));
  }
  return patch(scene, id, clean);
}

export type Handle = "resize" | "rotate";

/** What dragging a handle to the floor point (x, z) does. Resizing keeps the centre and follows
 * the pointer in the object's own frame; turning aims the back handle at the pointer, in 5 degree steps. */
export function reshapeObject(scene: Scene, id: string, handle: Handle, x: number, z: number): Scene {
  const o = scene.objects.find((q) => q.id === id);
  if (!o) return scene;
  const dx = x - o.x;
  const dz = z - o.z;
  if (handle === "rotate") return rotateObject(scene, id, Math.round(((Math.atan2(dx, -dz) * 180) / Math.PI) / 5) * 5);
  const r = (o.rotation * Math.PI) / 180;
  const local = { x: dx * Math.cos(r) + dz * Math.sin(r), z: -dx * Math.sin(r) + dz * Math.cos(r) };
  const side = (v: number) => Math.max(0.1, Math.round((Math.abs(v) * 2) / 0.05) * 0.05);
  return resizeObject(scene, id, { w: side(local.x), d: side(local.z) });
}

/** Slides a door or window along its wall, keeping all of it on the wall. */
export function moveOpening(scene: Scene, id: string, offset: number): Scene {
  const { width, depth } = scene.room;
  return {
    ...scene,
    openings: scene.openings.map((o) => {
      if (o.id !== id) return o;
      const wall = o.wall === "north" || o.wall === "south" ? width : depth;
      return { ...o, offset: Math.max(o.width / 2, Math.min(wall - o.width / 2, r2(snap(offset, 0.05)))) };
    }),
  };
}

export const updateObject = (scene: Scene, id: string, change: Partial<SceneObject>): Scene =>
  patch(scene, id, change);

export const removeObject = (scene: Scene, id: string): Scene => ({
  ...scene,
  objects: scene.objects.filter((o) => o.id !== id),
});

/** The same object as another asset: place, turn, price and procurement link stay; the look and
 * size are the new asset's. */
export function replaceAsset(scene: Scene, id: string, asset: CatalogueAsset): Scene {
  return patch(scene, id, {
    asset: asset.id,
    label: asset.label,
    w: asset.w,
    d: asset.d,
    h: asset.h,
    elevation: asset.elevation,
    color: asset.color,
    material: asset.material,
    solid: asset.kind !== "decor" || asset.id !== "rug",
    recolor: false,
  });
}

export function newId(scene: Scene, base: string): string {
  const used = new Set([...scene.objects.map((o) => o.id), ...scene.openings.map((o) => o.id)]);
  for (let n = 1; ; n++) {
    const id = `${base.slice(0, 30)}_${n}`;
    if (!used.has(id)) return id;
  }
}

/** The first free grid position for a footprint, scanning from the room centre outwards. */
export function findSpot(scene: Scene, candidate: SceneObject): { x: number; z: number } {
  const { width, depth } = scene.room;
  const step = 0.2;
  const cells: [number, number][] = [];
  for (let x = step; x < width; x += step) for (let z = step; z < depth; z += step) cells.push([x, z]);
  cells.sort((a, b) => Math.hypot(a[0] - width / 2, a[1] - depth / 2) - Math.hypot(b[0] - width / 2, b[1] - depth / 2));
  for (const [x, z] of cells) {
    const trial = { ...candidate, x: r2(x), z: r2(z) };
    if (!insideRoom(trial, scene.room)) continue;
    const next = { ...scene, objects: [...scene.objects, trial] };
    if (!problemIds(next).has(trial.id)) return { x: trial.x, z: trial.z };
  }
  return { x: width / 2, z: depth / 2 };
}

export function addAsset(scene: Scene, asset: CatalogueAsset): { scene: Scene; id: string } {
  const id = newId(scene, asset.id);
  const base: SceneObject = {
    id,
    asset: asset.id,
    label: asset.label,
    x: 0,
    z: 0,
    elevation: asset.elevation,
    rotation: 0,
    w: asset.w,
    d: asset.d,
    h: asset.h,
    color: asset.color,
    material: asset.material,
    cost: null,
    procurement_item: null,
    user_edited: true,
    recolor: false,
    solid: asset.kind !== "decor" || asset.id !== "rug",
  };
  const spot = findSpot(scene, base);
  return { scene: { ...scene, objects: [...scene.objects, { ...base, ...spot }] }, id };
}

export function duplicateObject(scene: Scene, id: string): { scene: Scene; id: string } | null {
  const o = scene.objects.find((q) => q.id === id);
  if (!o) return null;
  const copy: SceneObject = { ...o, id: newId(scene, o.asset), user_edited: true };
  const spot = findSpot(scene, copy);
  return { scene: { ...scene, objects: [...scene.objects, { ...copy, ...spot }] }, id: copy.id };
}

/** An undo/redo history of whole scenes. Scenes are small, so snapshots are simpler and safer
 * than inverse operations. */
export interface History {
  past: Scene[];
  present: Scene;
  future: Scene[];
}

export const startHistory = (scene: Scene): History => ({ past: [], present: scene, future: [] });
export const MAX_HISTORY = 100;

export function commit(h: History, scene: Scene): History {
  if (scene === h.present) return h;
  return { past: [...h.past, h.present].slice(-MAX_HISTORY), present: scene, future: [] };
}
export const undo = (h: History): History =>
  h.past.length ? { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future] } : h;
export const redo = (h: History): History =>
  h.future.length ? { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1) } : h;
