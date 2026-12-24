import { BoxGeometry, CylinderGeometry, SphereGeometry, type BufferGeometry } from "three";
import type { Material, Part } from "../../types/product";

export const LOOK: Record<Material, { color: string; metalness: number; roughness: number; opacity?: number }> = {
  plastic: { color: "#c9ced6", metalness: 0, roughness: 0.45 },
  aluminium: { color: "#b8bcc2", metalness: 0.9, roughness: 0.35 },
  steel: { color: "#8d939b", metalness: 0.9, roughness: 0.4 },
  wood: { color: "#a9794c", metalness: 0, roughness: 0.75 },
  rubber: { color: "#2b2b2b", metalness: 0, roughness: 0.95 },
  glass: { color: "#bfe3ee", metalness: 0, roughness: 0.05, opacity: 0.45 },
  fabric: { color: "#7a8fb5", metalness: 0, roughness: 1 },
  ceramic: { color: "#ece7df", metalness: 0, roughness: 0.2 },
};

/** A part's shape, in the same unit as `size`, turned so its height runs along its axis. */
export function shapeOf(part: Part, [w, d, h]: [number, number, number]): BufferGeometry {
  if (part.shape === "box") return new BoxGeometry(w, h, d);
  if (part.shape === "sphere") return new SphereGeometry(w / 2, 32, 20);
  // A cone is a truncated one: a real shade, funnel or lid is never a point.
  const round = part.shape === "cone" ? new CylinderGeometry(w * 0.15, w / 2, h, 40) : new CylinderGeometry(w / 2, d / 2, h, 40);
  if (part.axis === "left_right") round.rotateZ(-Math.PI / 2);
  if (part.axis === "front_back") round.rotateX(Math.PI / 2);
  return round;
}

export const radians = (part: Part): [number, number, number] => part.rotate.map((r) => (r * Math.PI) / 180) as [number, number, number];
