import type { Part, Product, Side } from "../../types/product";

/** Sizes are numbers or arithmetic over the product's parameters; the server evaluates the
 * same language (+ - * / and parentheses), so what is drawn here matches what is saved. */
export function evaluate(expr: string | number, params: Record<string, number>): number {
  if (typeof expr === "number") return expr;
  const tokens = expr.match(/\d+\.?\d*|\.\d+|[A-Za-z_]\w*|[()+\-*/]/g);
  if (!tokens || tokens.join("").length !== expr.replace(/\s+/g, "").length) throw new Error(`'${expr}' is not a size I can work out.`);
  let i = 0;
  const primary = (): number => {
    const t = tokens[i++];
    if (t === undefined) throw new Error(`'${expr}' is not a size I can work out.`);
    if (t === "-") return -primary();
    if (t === "(") {
      const v = sum();
      if (tokens[i++] !== ")") throw new Error(`'${expr}' is not a size I can work out.`);
      return v;
    }
    if (/^[\d.]/.test(t)) return Number(t);
    if (t in params) return params[t];
    throw new Error(`'${expr}' is not a size I can work out.`);
  };
  const product = (): number => {
    let v = primary();
    while (tokens[i] === "*" || tokens[i] === "/") v = tokens[i++] === "*" ? v * primary() : v / primary();
    return v;
  };
  const sum = (): number => {
    let v = product();
    while (tokens[i] === "+" || tokens[i] === "-") v = tokens[i++] === "+" ? v + product() : v - product();
    return v;
  };
  const result = sum();
  if (i !== tokens.length || !Number.isFinite(result)) throw new Error(`'${expr}' is not a size I can work out.`);
  return result;
}

export function sizeOf(p: Product, part: Part): [number, number, number] {
  try {
    return part.size.map((s) => evaluate(s, p.parameters)) as [number, number, number];
  } catch {
    return [10, 10, 10];
  }
}

type Vec = [number, number, number];

export const TAPERED = ["cylinder", "tray", "plant"];
export const ROUND = [...TAPERED, "cone", "ring"];

/** Three.js XYZ Euler order: z first, then y, then x. */
function turn([x, y, z]: Vec, degrees: number[]): Vec {
  const [a, b, c] = degrees.map((d) => (d * Math.PI) / 180);
  [x, y] = [x * Math.cos(c) - y * Math.sin(c), x * Math.sin(c) + y * Math.cos(c)];
  [x, z] = [x * Math.cos(b) + z * Math.sin(b), -x * Math.sin(b) + z * Math.cos(b)];
  [y, z] = [y * Math.cos(a) - z * Math.sin(a), y * Math.sin(a) + z * Math.cos(a)];
  return [x, y, z];
}

/** side -> the axis it faces, its direction, and the two axes `slide` moves along. */
const FACES: Record<Side, [number, number, [number, number]]> = {
  top: [1, 1, [0, 2]], bottom: [1, -1, [0, 2]],
  left: [0, -1, [2, 1]], right: [0, 1, [2, 1]],
  front: [2, 1, [0, 1]], back: [2, -1, [0, 1]], inside: [2, 0, [0, 1]],
};

/** Half the part's extent along its own x, y (height) and z (depth). */
function half(p: Product, part: Part): Vec {
  let [w, d, h] = sizeOf(p, part);
  if (TAPERED.includes(part.shape)) w = d = Math.max(w, d);
  else if (part.shape === "cone" || part.shape === "ring") d = w;
  else if (part.shape === "sphere") d = h = w;
  if (ROUND.includes(part.shape)) {
    if (part.axis === "left_right") [w, h] = [h, w];
    else if (part.axis === "front_back") [d, h] = [h, d];
  }
  return [w / 2, h / 2, d / 2];
}

/** From the parent's centre to a part mated to one of its faces. The server does the same sum. */
function matedOffset(p: Product, parent: Part, part: Part, side: Side): Vec {
  const [axis, direction, across] = FACES[side];
  const outer = half(p, parent);
  const inner = half(p, part);
  const rounded = parent.shape !== "box" && parent.axis === "upright" && axis === 1 && part.slide.every(Boolean);
  const anchor: Vec = [0, 0, 0];
  anchor[axis] = direction * outer[axis];
  across.forEach((k, i) => { anchor[k] = part.slide[i] * Math.max(0, outer[k] - inner[k]) * (rounded ? 0.7071 : 1); });
  const contact: Vec = [0, 0, 0];
  contact[axis] = direction * inner[axis];
  const face = turn(anchor, parent.rotate);
  const centre = turn(contact, part.rotate);
  return [face[0] + centre[0], face[1] + centre[1], face[2] + centre[2]];
}

export function positions(p: Product): Record<string, Vec> {
  const byId = new Map(p.parts.map((x) => [x.id, x]));
  const out: Record<string, Vec> = {};
  const at = (part: Part, depth = 0): Vec => {
    if (out[part.id]) return out[part.id];
    const parent = part.parent ? byId.get(part.parent) : undefined;
    const placed = parent && depth < 50;
    const base = placed ? at(parent, depth + 1) : [0, 0, 0];
    const mate = placed && part.side ? matedOffset(p, parent, part, part.side) : [0, 0, 0];
    return (out[part.id] = [0, 1, 2].map((k) => base[k] + mate[k] + part.at[k]) as Vec);
  };
  p.parts.forEach((x) => at(x));
  return out;
}

/** How far a round part reaches below and above its centre along one axis: it is two discs, one at
 * each end of its axis, so a turned one has no corners to count. The server does the same sum. */
function roundSpan(p: Product, part: Part, k: number): [number, number] {
  const [w, d, h] = sizeOf(p, part);
  const lengthwise = part.axis === "left_right" ? 0 : part.axis === "front_back" ? 2 : 1;
  const lean = turn([0, 1, 2].map((i) => Number(i === lengthwise)) as Vec, part.rotate)[k];
  const across = Math.sqrt(Math.max(0, 1 - lean * lean));
  if (part.shape === "ring") {
    const reach = (Math.max(0, w - h) / 2) * across + h / 2;
    return [-reach, reach];
  }
  const wide = Math.max(w, d);
  const [top, bottom] = part.shape === "cone" ? [0.3 * w, w] : part.shape === "plant" ? [wide, wide] : [w, d];
  const ends = [[(h / 2) * lean, (top / 2) * across], [(-h / 2) * lean, (bottom / 2) * across]];
  return [Math.min(...ends.map(([c, r]) => c - r)), Math.max(...ends.map(([c, r]) => c + r))];
}

/** Each part's lowest and highest x, y and z, with rotation taken into account. */
export function bounds(p: Product): Record<string, [Vec, Vec]> {
  return Object.fromEntries(Object.entries(positions(p)).map(([id, centre]) => {
    const part = p.parts.find((x) => x.id === id)!;
    const h = half(p, part);
    if (ROUND.includes(part.shape) || part.shape === "sphere") {
      const spans = [0, 1, 2].map((k) => (part.shape === "sphere" ? [-h[0], h[0]] : roundSpan(p, part, k)));
      return [id, [centre.map((c, k) => c + spans[k][0]) as Vec, centre.map((c, k) => c + spans[k][1]) as Vec]];
    }
    const edges = h.map((v, k) => turn([0, 1, 2].map((i) => (i === k ? v : 0)) as Vec, part.rotate));
    const reach = [0, 1, 2].map((k) => edges.reduce((sum, e) => sum + Math.abs(e[k]), 0));
    return [id, [centre.map((c, k) => c - reach[k]) as Vec, centre.map((c, k) => c + reach[k]) as Vec]];
  }));
}

/** Parts with something smaller inside them. A part centred on a post is around it, not in it. */
export function holdsParts(p: Product): Set<string> {
  const byId = new Map(p.parts.map((x) => [x.id, x]));
  return new Set(p.parts.flatMap((part) => {
    const parent = part.side === "inside" && part.parent ? byId.get(part.parent) : undefined;
    return parent && half(p, part)[0] <= half(p, parent)[0] ? [parent.id] : [];
  }));
}

/** The assembled product's overall width, depth and height, mm. */
export function overallSize(p: Product, without: ReadonlySet<string> = new Set()): Vec {
  const all = Object.entries(bounds(p)).filter(([id]) => !without.has(id)).map(([, box]) => box);
  if (!all.length) return [0, 0, 0];
  const span = [0, 1, 2].map((k) => Math.max(...all.map(([, hi]) => hi[k])) - Math.min(...all.map(([lo]) => lo[k])));
  return [span[0], span[2], span[1]];
}

/** The size without what sticks out of the sides, such as a tap or a handle and what it carries.
 * Null when nothing does, or when those parts are most of the product, as the arms on a post are. */
export function bodySize(p: Product): Vec | null {
  const out = new Set<string>();
  p.parts.forEach(() => p.parts.forEach((x) => { if ((x.side && ["left", "right", "front", "back"].includes(x.side)) || (x.parent && out.has(x.parent))) out.add(x.id); }));
  if (!out.size || out.size === p.parts.length) return null;
  const whole = overallSize(p);
  const body = overallSize(p, out);
  return body.every((b, k) => b >= 0.6 * whole[k]) && body.some((b, k) => whole[k] - b >= 1) ? body : null;
}

export const sizeText = (size: number[]) => size.map((v) => Math.round(v)).join(" × ");
