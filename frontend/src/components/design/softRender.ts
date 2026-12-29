import { Color, Euler, Matrix4, Quaternion, Vector3 } from "three";
import type { Product } from "../../types/product";
import { isSolar, LEAF_GREEN, LOOK, radians, shapeOf } from "./productGeometry";
import { holdsParts, positions, sizeOf } from "./productMath";

export interface SoftView {
  /** Degrees round the product, from its front right corner. */
  turn: number;
  explode: number;
  upToStep: number;
  selectedId?: string | null;
}

const SUN = new Vector3(0.45, 0.85, 0.35).normalize();

/** Paints the product with plain arithmetic instead of a graphics card, for browsers without
 * WebGL: the same geometry, sizes and colours, with a depth buffer, simple light and a shadow. */
export function paintProduct(product: Product, W: number, H: number, view: SoftView): Uint8ClampedArray<ArrayBuffer> {
  const out = new Uint8ClampedArray(W * H * 4);
  const parts = product.parts.filter((p) => p.step <= view.upToStep);
  const at = positions(product);
  const open = holdsParts(product);
  const yaw = Math.PI / 4 + (view.turn * Math.PI) / 180;
  const back = new Vector3(Math.sin(yaw) * 0.87, 0.5, Math.cos(yaw) * 0.87).normalize();
  const right = new Vector3(0, 1, 0).cross(back).normalize();
  const up = back.clone().cross(right);

  const solids = parts.map((p) => {
    const geometry = shapeOf(p, sizeOf(product, p));
    const place = new Matrix4().compose(
      new Vector3(...at[p.id].map((v, k) => v + p.explode[k] * view.explode)),
      new Quaternion().setFromEuler(new Euler(...radians(p))),
      new Vector3(1, 1, 1),
    );
    const points = geometry.attributes.position.clone().applyMatrix4(place);
    const normals = geometry.attributes.normal.clone().transformDirection(place);
    const index = geometry.index ? Array.from(geometry.index.array) : Array.from({ length: points.count }, (_, i) => i);
    const look = LOOK[p.material];
    const solar = isSolar(p);
    const colour = new Color(solar ? "#1b3566" : p.shape === "plant" ? LEAF_GREEN : p.color ?? look.color).convertLinearToSRGB();
    const local = geometry.attributes.position;
    const alpha = open.has(p.id) ? 0.35 : solar ? 1 : look.opacity ?? 1;
    geometry.dispose();
    return { points, normals, index, colour, alpha, solar, local, size: sizeOf(product, p), glow: Boolean(look.glow), picked: p.id === view.selectedId };
  });
  if (!solids.length) return out;

  // Fit everything, and its shadow on the ground, in the frame.
  const v = new Vector3();
  const lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
  let ground = Infinity;
  for (const s of solids) for (let i = 0; i < s.points.count; i++) {
    v.fromBufferAttribute(s.points, i);
    ground = Math.min(ground, v.y);
    [v.dot(right), v.dot(up)].forEach((c, k) => { lo[k] = Math.min(lo[k], c); hi[k] = Math.max(hi[k], c); });
  }
  const scale = Math.min((W * 0.8) / Math.max(1, hi[0] - lo[0]), (H * 0.78) / Math.max(1, hi[1] - lo[1]));
  const mid = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2];
  const project = (p: Vector3): [number, number, number] => [W / 2 + (p.dot(right) - mid[0]) * scale, H / 2 - (p.dot(up) - mid[1]) * scale, p.dot(back)];

  /** Visits every pixel of a triangle with its three weights. */
  const fill = (a: number[], b: number[], c: number[], paint: (at: number, wa: number, wb: number, wc: number) => void) => {
    const area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    if (Math.abs(area) < 1e-6) return;
    const x0 = Math.max(0, Math.floor(Math.min(a[0], b[0], c[0]))), x1 = Math.min(W - 1, Math.ceil(Math.max(a[0], b[0], c[0])));
    const y0 = Math.max(0, Math.floor(Math.min(a[1], b[1], c[1]))), y1 = Math.min(H - 1, Math.ceil(Math.max(a[1], b[1], c[1])));
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const px = x + 0.5, py = y + 0.5;
      const wa = ((b[0] - px) * (c[1] - py) - (b[1] - py) * (c[0] - px)) / area;
      const wb = ((c[0] - px) * (a[1] - py) - (c[1] - py) * (a[0] - px)) / area;
      const wc = 1 - wa - wb;
      if (wa >= -1e-4 && wb >= -1e-4 && wc >= -1e-4) paint(y * W + x, wa, wb, wc);
    }
  };

  const corner = [new Vector3(), new Vector3(), new Vector3()];
  for (const s of solids) for (let i = 0; i + 2 < s.index.length; i += 3) {
    const [a, b, c] = corner.map((p, k) => {
      p.fromBufferAttribute(s.points, s.index[i + k]);
      return project(p.addScaledVector(SUN, -(p.y - ground) / SUN.y));
    });
    fill(a, b, c, (n) => { out[n * 4 + 3] = 46; });
  }

  const depth = new Float32Array(W * H).fill(-Infinity);
  const normal = new Vector3();
  for (const s of [...solids].sort((a, b) => b.alpha - a.alpha)) for (let i = 0; i + 2 < s.index.length; i += 3) {
    const ids = [s.index[i], s.index[i + 1], s.index[i + 2]];
    const [a, b, c] = ids.map((id, k) => project(corner[k].fromBufferAttribute(s.points, id)));
    const lit = ids.map((id) => {
      normal.fromBufferAttribute(s.normals, id);
      if (normal.dot(back) < 0) normal.negate();
      return s.glow ? 1.05 : 0.5 + 0.12 * normal.y + 0.48 * Math.max(0, normal.dot(SUN));
    });
    fill(a, b, c, (n, wa, wb, wc) => {
      const z = a[2] * wa + b[2] * wb + c[2] * wc;
      if (z <= depth[n] + 1e-3) return;
      if (s.alpha === 1) depth[n] = z;
      const light = lit[0] * wa + lit[1] * wb + lit[2] * wc;
      let rgb = [s.colour.r, s.colour.g, s.colour.b];
      if (s.solar) {
        const mix = (axis: "getX" | "getZ") => s.local[axis](ids[0]) * wa + s.local[axis](ids[1]) * wb + s.local[axis](ids[2]) * wc;
        const line = (value: number, size: number, cells: number) => (((value / size + 0.5) * cells) % 1 + 1) % 1 < 0.07;
        if (line(mix("getX"), s.size[0], 8) || line(mix("getZ"), s.size[1], 4)) rgb = [0.72, 0.77, 0.84];
      }
      if (s.picked) rgb = [rgb[0] * 0.6 + 0.38, rgb[1] * 0.6 + 0.27, rgb[2] * 0.6 + 0.04];
      const under = out[n * 4 + 3] === 255 ? 1 : 0;
      for (let k = 0; k < 3; k++) {
        const now = Math.min(1, rgb[k] * light) * 255;
        out[n * 4 + k] = under ? now * s.alpha + out[n * 4 + k] * (1 - s.alpha) : now;
      }
      out[n * 4 + 3] = under || s.alpha === 1 ? 255 : Math.max(out[n * 4 + 3], s.alpha * 255);
    });
  }
  return out;
}
