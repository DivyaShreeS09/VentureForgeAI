import { useEffect, useRef, useState, type RefObject } from "react";
import { route, type Point } from "./route";

/** Position inside `root`, ignoring transforms, so an entrance in progress does not bend the path. */
function centre(element: HTMLElement, root: HTMLElement): Point {
  let [x, y] = [element.offsetWidth / 2, element.offsetHeight / 2];
  for (let at: HTMLElement | null = element; at && at !== root; at = at.offsetParent as HTMLElement | null) {
    x += at.offsetLeft;
    y += at.offsetTop;
  }
  return [x, y];
}

/** Where the path begins on wide screens: across the page and above the journey, at the middle of the
 * hero film's lower edge. */
function source(journey: HTMLElement): Point {
  const film = document.querySelector(".hero-film")?.getBoundingClientRect();
  const { top, left, width } = journey.getBoundingClientRect();
  return film ? [film.left + film.width / 2 - left, top - film.bottom + 5] : [width * 0.62, 250];
}
const STRANDS = [["path-haze", 34], ["path-glow", 15], ["path-body", 5], ["path-core", 1.6]] as const;

/** The golden path through every `[data-node]` of `root`, in order. The lit copy is uncovered by the
 * page's own scrolling (see `.path-lit` in index.css); a pulse runs along the stretch being read. */
export function LightPath({ root, active, still }: { root: RefObject<HTMLElement>; active: number; still: boolean }) {
  const [size, setSize] = useState<Point>([0, 0]);
  const [path, setPath] = useState<ReturnType<typeof route>>();
  const pulse = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const element = root.current;
    if (!element) return;
    const measure = () => {
      const points = [...element.querySelectorAll<HTMLElement>("[data-node]")].map((node) => centre(node, element));
      if (points.length < 2 || !element.offsetWidth) return;
      const [from, lead] = element.offsetWidth < 1024 ? [0, 0] : source(element);
      setSize([element.offsetWidth, element.offsetHeight + lead]);
      setPath(route([lead ? [from, 0] : [points[0][0], points[0][1] - 52], ...points.map(([x, y]): Point => [x, y + lead])]));
    };
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    observer.observe(document.body); // the hero above can change height on its own
    return () => observer.disconnect();
  }, [root]);

  useEffect(() => {
    const stretch = path?.stretches[active + 1];
    if (!stretch || still || !pulse.current?.animate) return;
    const last = stretch.length - 1;
    const run = pulse.current.animate(
      stretch.map(([x, y], i) => ({ transform: `translate(${x}px, ${y}px)`, opacity: i === 0 || i === last ? 0 : 1 })),
      { duration: 4200, iterations: Infinity, easing: "ease-in-out" },
    );
    return () => run.cancel();
  }, [path, active, still]);

  if (!path) return null;
  const narrow = size[0] < 1024;
  const drawing = (
    <svg width={size[0]} height={size[1]} viewBox={`0 0 ${size[0]} ${size[1]}`} fill="none" className="block">
      {STRANDS.map(([name, width]) => <path key={name} d={path.line} className={name} strokeWidth={narrow ? width * 0.6 : width} strokeLinecap="round" />)}
      {!narrow && <path d={path.line} className="path-core" strokeWidth={0.8} transform="translate(7 3)" opacity={0.6} />}
      {!narrow && <path d={path.line} className="path-core" strokeWidth={0.8} transform="translate(-8 -4)" opacity={0.45} />}
    </svg>
  );
  return (
    <div aria-hidden="true" className="path-field pointer-events-none absolute inset-x-0 bottom-0 -z-10" style={{ height: size[1] }}>
      <div className="absolute inset-0 opacity-25">{drawing}</div>
      <div className="path-lit absolute inset-0 overflow-clip"><div className="path-lit-inner">{drawing}</div></div>
      <span ref={pulse} className="path-pulse" />
    </div>
  );
}
