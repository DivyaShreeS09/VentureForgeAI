import { BufferGeometry, Float32BufferAttribute } from "three";

type V3 = [number, number, number];

/** Pointed leaves fanning out of the origin, in a ball one unit wide. `spread` below 1 keeps them
 * upright; above it they arch and hang. The same numbers always give the same plant. */
export function leaves(count: number, spread: number, seed: number): BufferGeometry {
  let s = seed;
  const rand = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  const points: number[] = [];
  for (let i = 0; i < count; i++) {
    const turn = i * 2.4 + rand() * 0.5;
    const lean = Math.min(1.5, (0.25 + rand()) * spread);
    const length = 0.55 + rand() * 0.45;
    const wide = 0.07 + rand() * 0.06;
    const [cx, cz] = [Math.cos(turn), Math.sin(turn)];
    const at = (f: number, side: number): V3 => {
      const bend = lean * (0.55 + 0.6 * f);
      const out = Math.sin(bend) * length * f;
      return [cx * out - cz * side, Math.cos(bend) * length * f, cz * out + cx * side];
    };
    const [root, left, right, tip] = [at(0.08, 0), at(0.55, wide), at(0.55, -wide), at(1, 0)];
    points.push(...root, ...left, ...tip, ...root, ...tip, ...right);
  }
  const shape = new BufferGeometry();
  shape.setAttribute("position", new Float32BufferAttribute(points, 3));
  shape.computeVertexNormals();
  return shape;
}
