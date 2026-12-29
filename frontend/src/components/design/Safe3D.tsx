import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

export function webglAvailable(): boolean {
  try {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");
    // Browsers allow only a few contexts at once, so the one used for asking is given back.
    gl?.getExtension?.("WEBGL_lose_context")?.loseContext();
    return Boolean(gl);
  } catch {
    return false;
  }
}

class Catch extends Component<{ fallback: ReactNode; onFail?: () => void; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError = () => ({ failed: true });
  componentDidCatch() {
    this.props.onFail?.();
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

/** Draws 3D when the browser can, and `fallback` when it cannot, fails while starting or loses the
 * graphics card later. A picture that cannot be drawn must never take the page with it. */
export function Safe3D({ children, fallback, onFail }: { children: ReactNode; fallback: ReactNode; onFail?: () => void }) {
  const possible = useMemo(webglAvailable, []);
  const [lost, setLost] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const failed = useRef(onFail);
  failed.current = onFail;
  useEffect(() => {
    if (!possible) failed.current?.();
    const node = box.current;
    // The event does not bubble, but it can be caught on the way down.
    const drop = () => { setLost(true); failed.current?.(); };
    node?.addEventListener("webglcontextlost", drop, true);
    return () => node?.removeEventListener("webglcontextlost", drop, true);
  }, [possible]);
  if (!possible || lost) return <>{fallback}</>;
  return <div ref={box} className="contents"><Catch fallback={fallback} onFail={onFail}>{children}</Catch></div>;
}
