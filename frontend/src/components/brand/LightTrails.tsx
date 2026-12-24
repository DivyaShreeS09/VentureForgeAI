import { useEffect, useRef } from "react";
import { useIsDark } from "../../theme/ThemeProvider";

type Point = [number, number];
/** A ribbon of light: a curve through four points (fractions of the area), opened out into many
 * fine strands that spread by a different amount at each point, so the ribbon twists. */
interface Ribbon { curve: [Point, Point, Point, Point]; spread: [number, number, number, number]; strands: number; strength: number }

/** A ring of light seen at an angle, brightest on one side. Sizes are fractions of the height. */
interface Ring { centre: Point; radii: Point; tilt: number; strands: number; strength: number; bright: number }

const RINGS: Ring[] = [
  { centre: [0.74, 0.44], radii: [0.78, 0.3], tilt: -0.28, strands: 46, strength: 0.5, bright: 0.5 },
  { centre: [0.74, 0.43], radii: [0.66, 0.42], tilt: -0.62, strands: 26, strength: 0.34, bright: 0 },
];

const RIBBONS: Record<"hero" | "corner" | "cover", Ribbon[]> = {
  hero: [
    { curve: [[0.34, 1.05], [0.62, 0.86], [0.7, 0.3], [1.06, -0.06]], spread: [0.02, 0.2, -0.13, 0.1], strands: 90, strength: 0.34 },
    { curve: [[0.5, -0.05], [0.6, 0.34], [0.86, 0.5], [1.06, 0.92]], spread: [0.1, -0.08, 0.16, 0.03], strands: 70, strength: 0.22 },
    { curve: [[-0.05, 0.98], [0.2, 1.06], [0.46, 0.86], [0.66, 1.08]], spread: [0.02, 0.07, -0.05, 0.03], strands: 40, strength: 0.4 },
  ],
  cover: [
    { curve: [[-0.05, 1.05], [0.3, 0.7], [0.55, 0.5], [1.05, -0.05]], spread: [0.1, 0.5, -0.4, 0.3], strands: 80, strength: 0.42 },
    { curve: [[-0.05, 0.3], [0.35, 0.05], [0.6, 1.1], [1.05, 0.7]], spread: [0.05, 0.34, -0.3, 0.2], strands: 60, strength: 0.34 },
  ],
  corner: [
    { curve: [[0.46, -0.06], [0.64, 0.12], [0.78, -0.02], [1.05, 0.2]], spread: [0.02, 0.1, -0.09, 0.05], strands: 60, strength: 0.36 },
    { curve: [[0.62, 1.06], [0.8, 0.84], [0.92, 0.96], [1.05, 0.7]], spread: [0.02, 0.08, -0.07, 0.04], strands: 50, strength: 0.4 },
    { curve: [[-0.05, 0.86], [0.06, 0.98], [0.2, 0.94], [0.32, 1.06]], spread: [0.05, -0.05, 0.04, 0.01], strands: 34, strength: 0.32 },
  ],
};

function paintRings(ctx: CanvasRenderingContext2D, w: number, h: number, dark: boolean) {
  const [deep, bright] = dark ? ["200, 122, 26", "255, 218, 130"] : ["206, 148, 44", "240, 178, 66"];
  for (const { centre, radii, tilt, strands, strength, bright: from } of RINGS) {
    const x = centre[0] * w;
    const y = centre[1] * h;
    for (let i = 0; i < strands; i++) {
      const t = i / (strands - 1) - 0.5;
      const alpha = strength * (0.1 + 0.36 * Math.cos(t * Math.PI));
      const metal = ctx.createConicGradient(from * Math.PI * 2, x, y);
      metal.addColorStop(0, `rgba(${bright}, ${alpha * 1.8})`);
      metal.addColorStop(0.3, `rgba(${deep}, ${alpha * 0.5})`);
      metal.addColorStop(0.6, `rgba(${bright}, ${alpha})`);
      metal.addColorStop(0.8, `rgba(${deep}, ${alpha * 0.2})`);
      metal.addColorStop(1, `rgba(${bright}, ${alpha * 1.8})`);
      ctx.strokeStyle = metal;
      ctx.lineWidth = i === 0 || i === strands - 1 ? 1.6 : 0.8;
      ctx.beginPath();
      ctx.ellipse(x, y, radii[0] * h * (1 + t * 0.1), radii[1] * h * (1 + t * 0.16), tilt + t * 0.12, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
}

function paint(canvas: HTMLCanvasElement, variant: keyof typeof RIBBONS, dark: boolean) {
  const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  const ctx = w && h ? canvas.getContext("2d") : null;
  if (!ctx) return;
  canvas.width = w * ratio;
  canvas.height = h * ratio;
  ctx.scale(ratio, ratio);
  // Overlapping strands add up to a bright core on black; on white they have to darken instead.
  ctx.globalCompositeOperation = dark ? "lighter" : "source-over";
  if (variant === "hero") paintRings(ctx, w, h, dark);
  for (const { curve, spread, strands, strength } of RIBBONS[variant]) {
    const [a, b, c, d] = curve;
    for (let i = 0; i < strands; i++) {
      const t = i / (strands - 1) - 0.5;
      const at = (p: Point, k: number): Point => [(p[0] + t * spread[k] * 0.45) * w, (p[1] + t * spread[k]) * h];
      const [p0, p1, p2, p3] = [at(a, 0), at(b, 1), at(c, 2), at(d, 3)];
      const edge = Math.abs(t) > 0.46 ? 2.6 : 1;
      const alpha = strength * (0.16 + 0.3 * Math.cos(t * Math.PI)) * edge * (dark ? 0.62 : 0.5);
      const metal = ctx.createLinearGradient(p0[0], p0[1], p3[0], p3[1]);
      const [deep, bright] = dark ? ["190, 112, 22", "255, 206, 104"] : ["206, 148, 44", "244, 190, 88"];
      metal.addColorStop(0, `rgba(${deep}, 0)`);
      metal.addColorStop(0.25, `rgba(${deep}, ${alpha})`);
      metal.addColorStop(0.55 + t * 0.2, `rgba(${bright}, ${alpha * 1.7})`);
      metal.addColorStop(1, `rgba(${deep}, 0)`);
      ctx.strokeStyle = metal;
      ctx.lineWidth = edge > 1 ? 1.3 : 0.8;
      ctx.beginPath();
      ctx.moveTo(...p0);
      ctx.bezierCurveTo(...p1, ...p2, ...p3);
      ctx.stroke();
    }
  }
}

/** Golden light trails. They are painted once per size and theme; only a slow transform moves
 * afterwards, so an open page costs nothing on the main thread. */
export function LightTrails({ variant, className = "" }: { variant: keyof typeof RIBBONS; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const dark = useIsDark();
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => paint(canvas, variant, dark));
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [variant, dark]);
  return <canvas ref={ref} aria-hidden="true" className={`trail-drift pointer-events-none h-full w-full ${className}`} />;
}
