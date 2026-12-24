import { useEffect, useRef } from "react";
import { useIsDark } from "../../theme/ThemeProvider";
import { Stars } from "../layout/AmbientBackground";
import { shade } from "./shade";
import { NEBULA } from "./shaders";

/** Runs `draw` once the canvas is within two and a half windows of being seen, and again when its size or
 * the theme changes, but not for every step of a resize. */
function usePicture(draw: (canvas: HTMLCanvasElement, dark: boolean) => void | Promise<void>) {
  const ref = useRef<HTMLCanvasElement>(null);
  const dark = useIsDark();
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    let timer = 0;
    const observer = new ResizeObserver(() => {
      clearTimeout(timer);
      timer = window.setTimeout(() => {
        if (!canvas.clientWidth || !canvas.clientHeight) return;
        void Promise.resolve(draw(canvas, dark)).then(() => (canvas.dataset.painted = ""));
      }, canvas.dataset.painted === undefined ? 0 : 160);
    });
    const near = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      near.disconnect();
      observer.observe(canvas);
    }, { rootMargin: "250% 0px" });
    near.observe(canvas);
    return () => {
      clearTimeout(timer);
      near.disconnect();
      observer.disconnect();
    };
  }, [draw, dark]);
  return ref;
}

/** A shader picture painted once per size and theme. The graphics context is given back at once, so
 * the page holds only a finished image. `detail` is pixels painted for each pixel shown. */
export function Painted({ fragment, detail = 1, className = "" }: { fragment: string; detail?: number; className?: string }) {
  const draw = useRef(async (canvas: HTMLCanvasElement, dark: boolean) => {
    const scale = Math.min(detail, 1600 / canvas.clientWidth);
    const press = document.createElement("canvas");
    press.width = canvas.clientWidth * scale;
    press.height = canvas.clientHeight * scale;
    const print = await shade(press, fragment);
    if (!print) return;
    print(0, dark);
    canvas.width = press.width;
    canvas.height = press.height;
    canvas.getContext("2d")?.drawImage(press, 0, 0);
    press.getContext("webgl")?.getExtension("WEBGL_lose_context")?.loseContext();
  });
  return <canvas ref={usePicture(draw.current)} aria-hidden="true" className={`scene pointer-events-none ${className}`} />;
}

const starfield = (count: number, size: number) => (canvas: HTMLCanvasElement, dark: boolean) => {
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const [w, h] = [canvas.clientWidth, canvas.clientHeight];
  canvas.width = w * ratio;
  canvas.height = h * ratio;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.scale(ratio, ratio);
  // The same sky on every visit: a small repeatable random sequence.
  let seed = count;
  const next = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < (count * w * h) / 1e6; i++) {
    const [x, y, r] = [next() * w, next() * h, size * (0.35 + next() ** 6 * 1.6)];
    ctx.fillStyle = dark ? `hsl(${next() > 0.6 ? 38 : 212} 80% 86% / ${0.2 + next() * 0.6})` : `hsl(${next() > 0.5 ? 40 : 250} 50% 58% / ${0.1 + next() * 0.3})`;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
};
const FAR = starfield(230, 0.7);
const NEAR = starfield(34, 1.25);

/** The sky behind the landing page. It stays with the window while its layers slide at different
 * speeds, so the page has depth and no seams. */
export function Cosmos() {
  const far = usePicture(FAR);
  const near = usePicture(NEAR);
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="cosmos-sky absolute inset-0" />
      <Painted fragment={NEBULA} detail={0.5} className="drift-far absolute inset-x-0 top-0 h-[150vh] w-full" />
      <canvas ref={far} className="scene drift-far absolute inset-x-0 top-0 h-[150vh] w-full" />
      <div className="drift-near absolute inset-x-0 top-0 h-[200vh]">
        <canvas ref={near} className="scene float h-full w-full" />
        <Stars />
      </div>
    </div>
  );
}
