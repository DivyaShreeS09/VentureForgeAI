import { CanvasTexture, CylinderGeometry, LatheGeometry, SphereGeometry, SRGBColorSpace, TorusGeometry, Vector2, type BufferGeometry } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import type { Material, Part } from "../../types/product";
import { leaves } from "./leafGeometry";

export const LOOK: Record<Material, { color: string; metalness: number; roughness: number; opacity?: number; glow?: boolean }> = {
  plastic: { color: "#c9ced6", metalness: 0, roughness: 0.45 },
  aluminium: { color: "#d3d7dc", metalness: 0.75, roughness: 0.34 },
  steel: { color: "#aeb4bb", metalness: 0.75, roughness: 0.32 },
  wood: { color: "#a9794c", metalness: 0, roughness: 0.75 },
  rubber: { color: "#2b2b2b", metalness: 0, roughness: 0.95 },
  glass: { color: "#bfe3ee", metalness: 0, roughness: 0.05, opacity: 0.45 },
  fabric: { color: "#7a8fb5", metalness: 0, roughness: 1 },
  ceramic: { color: "#ece7df", metalness: 0, roughness: 0.2 },
  light: { color: "#fff4d6", metalness: 0, roughness: 0.6, glow: true },
};

/** A flat solar panel is drawn with its cells, so it does not read as plain glass. */
export const isSolar = (part: Part) => part.shape === "box" && /solar|photovolt/i.test(part.name) && !/box|frame|mount|bracket/i.test(part.name);

let cells: CanvasTexture | undefined;
export function solarCells(): CanvasTexture {
  if (cells) return cells;
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 256;
  const draw = canvas.getContext("2d");
  if (draw) {
    draw.fillStyle = "#c3ccd8";
    draw.fillRect(0, 0, 512, 256);
    for (let x = 0; x < 10; x++) for (let y = 0; y < 5; y++) {
      const shade = draw.createLinearGradient(x * 50 + 8, y * 49 + 6, x * 50 + 54, y * 49 + 52);
      shade.addColorStop(0, "#23417a");
      shade.addColorStop(1, "#152a55");
      draw.fillStyle = shade;
      draw.fillRect(x * 50 + 8, y * 49 + 7, 46, 45);
    }
  }
  cells = new CanvasTexture(canvas);
  cells.colorSpace = SRGBColorSpace;
  return cells;
}

export const LEAF_GREEN = "#4c8a54";

/** A solid of revolution with softened rims, from the outline of one side. */
const turned = (points: [number, number][]) => new LatheGeometry(points.map(([r, y]) => new Vector2(Math.max(0, r), y)), 56);

function cylinder(top: number, bottom: number, h: number): BufferGeometry {
  const edge = Math.min(top, bottom, h) * 0.08;
  return turned([[0, -h / 2], [bottom - edge, -h / 2], [bottom, -h / 2 + edge], [top, h / 2 - edge], [top - edge, h / 2], [0, h / 2]]);
}

/** An open-topped vessel with walls and a floor. */
function vessel(top: number, bottom: number, h: number): BufferGeometry {
  const wall = Math.max(1, Math.min(top, bottom) * 0.05);
  const edge = Math.min(wall / 2, h * 0.1);
  return turned([[0, -h / 2], [bottom - edge, -h / 2], [bottom, -h / 2 + edge], [top, h / 2 - edge], [top - edge, h / 2], [top - wall, h / 2 - edge], [Math.min(bottom, top) - wall, -h / 2 + h * 0.55], [0, -h / 2 + h * 0.55]]);
}

/** A part's shape, in the same unit as `size`, turned so its height runs along its axis. */
export function shapeOf(part: Part, [w, d, h]: [number, number, number]): BufferGeometry {
  if (part.shape === "box") return new RoundedBoxGeometry(w, h, d, 3, Math.min(w, h, d) * 0.12);
  if (part.shape === "sphere") return new SphereGeometry(w / 2, 32, 20);
  // A cone is a truncated one: a real shade, funnel or lid is never a point.
  const round = part.shape === "cone" ? new CylinderGeometry(w * 0.15, w / 2, h, 40)
    : part.shape === "tray" ? vessel(w / 2, d / 2, h)
    : part.shape === "ring" ? new TorusGeometry(w / 2 - h / 2, h / 2, 16, 72).rotateX(Math.PI / 2)
    : part.shape === "plant" ? leaves(46, 0.9, 5).scale(Math.max(w, d) * 0.62, h, Math.max(w, d) * 0.62).translate(0, -h / 2, 0)
    : cylinder(w / 2, d / 2, h);
  if (part.axis === "left_right") round.rotateZ(-Math.PI / 2);
  if (part.axis === "front_back") round.rotateX(Math.PI / 2);
  return round;
}

export const radians = (part: Part): [number, number, number] => part.rotate.map((r) => (r * Math.PI) / 180) as [number, number, number];
