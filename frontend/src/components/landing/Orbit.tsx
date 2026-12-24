import { useEffect, useRef } from "react";
import { useIsDark } from "../../theme/ThemeProvider";
import { shade } from "./shade";
import { ORBIT } from "./shaders";

const WIDEST = 1100;

/** The hero's living picture: a world inside a ring of light. It rests while off screen or paused,
 * paints fewer pixels on a slow machine, and becomes a still there if that is not enough. */
export function Orbit({ still, className = "" }: { still: boolean; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const clock = useRef(3);
  const dark = useIsDark();

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    let draw: Awaited<ReturnType<typeof shade>>;
    let gone = false;
    let frame = 0;
    let last = 0;
    let slow = 0;
    let quality = 1;
    let visible = false;
    const fit = () => {
      if (!draw) return;
      const scale = Math.min(window.devicePixelRatio || 1, WIDEST / Math.max(canvas.clientWidth, 1)) * quality;
      canvas.width = canvas.clientWidth * scale;
      canvas.height = canvas.clientHeight * scale;
      draw(clock.current, dark);
    };
    const tick = (now: number) => {
      const step = last ? now - last : 16;
      last = now;
      clock.current += Math.min(step, 50) / 1000;
      slow = step > 24 ? slow + 1 : Math.max(0, slow - 0.5);
      if (slow > 30) {
        slow = 0;
        quality -= 0.3;
        if (quality < 0.35) return;
        fit();
      } else draw?.(clock.current, dark);
      frame = requestAnimationFrame(tick);
    };
    const run = () => {
      cancelAnimationFrame(frame);
      last = 0;
      if (draw && visible && !still && quality >= 0.35) frame = requestAnimationFrame(tick);
    };
    const size = new ResizeObserver(fit);
    const sight = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      run();
    });
    void shade(canvas, ORBIT).then((ready) => {
      if (gone || !ready) return;
      draw = ready;
      size.observe(canvas);
      sight.observe(canvas);
      canvas.dataset.painted = "";
    });
    return () => {
      gone = true;
      cancelAnimationFrame(frame);
      size.disconnect();
      sight.disconnect();
    };
  }, [dark, still]);

  return <canvas ref={ref} aria-hidden="true" className={`scene ${className}`} />;
}
