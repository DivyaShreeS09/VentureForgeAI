import type { Room, Scene, SceneObject } from "../../types/design";

/** Footprint maths, the same as the server's (`analysis/design_scene.py`); both are tested
 * against the shared cases in tests/design/geometry-cases.json. The server stays the
 * authority: this only gives instant feedback while dragging. */
export const EPS = 1e-3;
type Pt = [number, number];
type Footprint = Pick<SceneObject, "x" | "z" | "w" | "d" | "rotation">;

export function corners(o: Footprint): Pt[] {
  const a = (o.rotation * Math.PI) / 180;
  const ux = Math.cos(a), uz = Math.sin(a), vx = -Math.sin(a), vz = Math.cos(a);
  const hw = o.w / 2, hd = o.d / 2;
  return (
    [[-1, -1], [1, -1], [1, 1], [-1, 1]] as Pt[]
  ).map(([sx, sz]) => [o.x + sx * hw * ux + sz * hd * vx, o.z + sx * hw * uz + sz * hd * vz]);
}

function axes(p: Pt[]): Pt[] {
  return [0, 1].map((i) => {
    const ex = p[i + 1][0] - p[i][0], ez = p[i + 1][1] - p[i][1];
    const n = Math.hypot(ex, ez) || 1;
    return [-ez / n, ex / n] as Pt;
  });
}

function span(p: Pt[], axis: Pt): [number, number] {
  const v = p.map((q) => q[0] * axis[0] + q[1] * axis[1]);
  return [Math.min(...v), Math.max(...v)];
}

export function polygonsOverlap(a: Pt[], b: Pt[], margin = EPS): boolean {
  for (const axis of [...axes(a), ...axes(b)]) {
    const [loA, hiA] = span(a, axis);
    const [loB, hiB] = span(b, axis);
    if (hiA <= loB + margin || hiB <= loA + margin) return false;
  }
  return true;
}

export function insideRoom(o: Footprint, room: Pick<Room, "width" | "depth">): boolean {
  return corners(o).every(([x, z]) => x >= -EPS && x <= room.width + EPS && z >= -EPS && z <= room.depth + EPS);
}

export function collides(a: SceneObject, b: SceneObject): boolean {
  return (
    a.solid &&
    b.solid &&
    a.elevation < b.elevation + b.h - EPS &&
    b.elevation < a.elevation + a.h - EPS &&
    polygonsOverlap(corners(a), corners(b))
  );
}

/** Ids of objects that reach outside the room or overlap another solid object. */
export function problemIds(scene: Scene): Set<string> {
  const bad = new Set<string>();
  scene.objects.forEach((a, i) => {
    if (!insideRoom(a, scene.room)) bad.add(a.id);
    for (const b of scene.objects.slice(i + 1)) {
      if (collides(a, b)) {
        bad.add(a.id);
        bad.add(b.id);
      }
    }
  });
  return bad;
}
