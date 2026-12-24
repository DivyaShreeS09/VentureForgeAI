import { CanvasTexture, RepeatWrapping, SRGBColorSpace } from "three";
import type { FloorFinish } from "../../types/design";

/** Floor and material textures drawn on a canvas, so they need no download and work offline.
 * They are neutral (near-white or grey) patterns that the scene's own colour tints. */

const cache = new Map<string, CanvasTexture>();

function draw(key: string, size: number, paint: (g: CanvasRenderingContext2D, s: number) => void, repeat: number): CanvasTexture | null {
  const hit = cache.get(key);
  if (hit) return hit;
  if (typeof document === "undefined") return null;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const g = canvas.getContext("2d");
  if (!g) return null;
  paint(g, size);
  const tex = new CanvasTexture(canvas);
  tex.wrapS = tex.wrapT = RepeatWrapping;
  tex.colorSpace = SRGBColorSpace;
  tex.anisotropy = 8;
  tex.repeat.set(repeat, repeat);
  cache.set(key, tex);
  return tex;
}

/** A small deterministic random generator so a texture looks the same every time. */
function rng(seed: number) {
  let s = seed;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

function speckle(g: CanvasRenderingContext2D, s: number, count: number, alpha: number, seed: number) {
  const r = rng(seed);
  for (let i = 0; i < count; i++) {
    const v = r() > 0.5 ? 255 : 0;
    g.fillStyle = `rgba(${v},${v},${v},${r() * alpha})`;
    g.fillRect(r() * s, r() * s, 1 + r() * 2, 1 + r() * 2);
  }
}

const PAINT: Record<Exclude<FloorFinish, "plain">, (g: CanvasRenderingContext2D, s: number) => void> = {
  wood(g, s) {
    const r = rng(7);
    const planks = 6;
    const h = s / planks;
    for (let p = 0; p < planks; p++) {
      const tone = 205 + Math.floor(r() * 40);
      g.fillStyle = `rgb(${tone},${tone - 8},${tone - 22})`;
      g.fillRect(0, p * h, s, h);
      for (let k = 0; k < 40; k++) {
        g.strokeStyle = `rgba(90,60,30,${0.05 + r() * 0.12})`;
        g.lineWidth = 1;
        const y = p * h + r() * h;
        g.beginPath();
        g.moveTo(0, y);
        g.bezierCurveTo(s * 0.3, y + (r() - 0.5) * 4, s * 0.7, y + (r() - 0.5) * 4, s, y);
        g.stroke();
      }
      g.fillStyle = "rgba(40,25,10,0.55)";
      g.fillRect(0, p * h, s, 2);
      const cut = r() * s;
      g.fillRect(cut, p * h, 2, h);
    }
  },
  tile(g, s) {
    const n = 4;
    const t = s / n;
    const r = rng(11);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const v = 232 + Math.floor(r() * 18);
        g.fillStyle = `rgb(${v},${v},${v})`;
        g.fillRect(i * t, j * t, t, t);
      }
    }
    g.fillStyle = "rgba(70,70,70,0.7)";
    for (let i = 0; i <= n; i++) {
      g.fillRect(i * t - 1.5, 0, 3, s);
      g.fillRect(0, i * t - 1.5, s, 3);
    }
  },
  concrete(g, s) {
    g.fillStyle = "#d4d4d4";
    g.fillRect(0, 0, s, s);
    speckle(g, s, 5000, 0.22, 3);
    g.strokeStyle = "rgba(60,60,60,0.35)";
    g.lineWidth = 2;
    g.strokeRect(1, 1, s - 2, s - 2);
  },
  carpet(g, s) {
    g.fillStyle = "#e4e4e4";
    g.fillRect(0, 0, s, s);
    speckle(g, s, 14000, 0.3, 5);
  },
};

export function floorTexture(finish: FloorFinish, width: number, depth: number): CanvasTexture | null {
  if (finish === "plain") return null;
  const tile = finish === "tile" ? 1.2 : finish === "wood" ? 2.4 : 3;
  const tex = draw(`floor-${finish}`, 512, PAINT[finish], 1);
  if (!tex) return null;
  // The shared texture is repeated to the room's real size so planks and tiles keep their scale.
  const sized = tex.clone();
  sized.needsUpdate = true;
  sized.repeat.set(width / tile, depth / tile);
  return sized;
}

export function grainTexture(kind: "wood" | "fabric" | "plaster"): CanvasTexture | null {
  return draw(
    `grain-${kind}`,
    256,
    (g, s) => {
      g.fillStyle = "#f2f2f2";
      g.fillRect(0, 0, s, s);
      if (kind === "wood") {
        const r = rng(21);
        for (let i = 0; i < 90; i++) {
          g.strokeStyle = `rgba(80,50,20,${0.04 + r() * 0.1})`;
          const y = r() * s;
          g.beginPath();
          g.moveTo(0, y);
          g.bezierCurveTo(s * 0.3, y + (r() - 0.5) * 6, s * 0.7, y + (r() - 0.5) * 6, s, y);
          g.stroke();
        }
      } else {
        speckle(g, s, kind === "fabric" ? 9000 : 2500, kind === "fabric" ? 0.25 : 0.1, 9);
      }
    },
    kind === "plaster" ? 6 : 2,
  );
}
