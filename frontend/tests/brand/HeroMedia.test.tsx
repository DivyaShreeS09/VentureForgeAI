import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HeroMedia } from "../../src/components/brand/HeroMedia";

const state = vi.hoisted(() => ({ files: {} as Record<string, string>, dark: true, reduced: false }));

vi.mock("../../src/components/brand/media", () => ({
  mediaUrl: (name: string, dark: boolean, formats = ["webp"]) =>
    formats.map((f) => state.files[`${name}-${dark ? "dark" : "light"}.${f}`]).find(Boolean),
}));
vi.mock("../../src/theme/ThemeProvider", () => ({ useIsDark: () => state.dark }));
vi.mock("../../src/context/LanguageContext", () => ({ useLanguage: () => ({ t: (s: string) => s }) }));
vi.mock("framer-motion", () => ({ useReducedMotion: () => state.reduced }));

const POSTER = { "hero-poster-dark.webp": "/poster-dark.webp", "hero-poster-light.webp": "/poster-light.webp" };

const onPause = vi.fn();
const sight = { seen: (_: boolean) => {} };
const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
const pause = vi.spyOn(HTMLMediaElement.prototype, "pause").mockReturnValue();
vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);

describe("HeroMedia", () => {
  beforeEach(() => {
    Object.assign(state, { files: { ...POSTER, "hero-dark.webm": "/dark.webm", "hero-light.webm": "/light.webm" }, dark: true, reduced: false });
    vi.stubGlobal("IntersectionObserver", class {
      constructor(seen: (entries: { isIntersecting: boolean }[]) => void) { sight.seen = (isIntersecting) => seen([{ isIntersecting }]); }
      observe() {}
      disconnect() {}
    });
    play.mockClear();
    pause.mockClear();
  });

  it("draws its own scene until media is supplied", () => {
    state.files = {};
    const { container } = render(<HeroMedia paused={false} onPause={onPause} />);
    expect(container.querySelector("canvas")).not.toBeNull();
    expect(container.querySelector("video, img")).toBeNull();
  });

  it("plays the film of the theme and offers a pause button", () => {
    const { container } = render(<HeroMedia paused={false} onPause={onPause} />);
    expect(container.querySelector("source")?.getAttribute("src")).toBe("/dark.webm");
    fireEvent.click(screen.getByRole("button", { name: "Pause motion" }));
    expect(onPause).toHaveBeenCalledWith(true);
  });

  it("shows the still when motion is reduced", () => {
    state.reduced = true;
    const { container } = render(<HeroMedia paused={false} onPause={onPause} />);
    expect(container.querySelector("video")).toBeNull();
    expect(container.querySelector("img")?.getAttribute("src")).toBe("/poster-dark.webp");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("falls back to the still when the only film fails, and still tries the other theme's", () => {
    const { container, rerender } = render(<HeroMedia paused={false} onPause={onPause} />);
    fireEvent.error(container.querySelector("source")!);
    expect(container.querySelector("img")?.getAttribute("src")).toBe("/poster-dark.webp");
    state.dark = false;
    rerender(<HeroMedia paused={false} onPause={onPause} className="x" />);
    expect(container.querySelector("source")?.getAttribute("src")).toBe("/light.webm");
  });

  it("plays only while it is on screen in a visible tab", () => {
    render(<HeroMedia paused={false} onPause={onPause} />);
    sight.seen(true);
    expect(play).toHaveBeenCalledTimes(1);
    sight.seen(false);
    expect(pause).toHaveBeenCalledTimes(1);
    sight.seen(true);
    vi.spyOn(document, "hidden", "get").mockReturnValueOnce(true);
    fireEvent(document, new Event("visibilitychange"));
    expect(pause).toHaveBeenCalledTimes(2);
  });

  it("carries on from the same moment in the other theme, hidden until that frame is there", () => {
    const { container, rerender } = render(<HeroMedia paused={false} onPause={onPause} />);
    container.querySelector("video")!.currentTime = 7.5;
    state.dark = false;
    rerender(<HeroMedia paused={false} onPause={onPause} className="x" />);
    const light = container.querySelector("video")!;
    fireEvent.loadedMetadata(light);
    expect(light.currentTime).toBe(7.5);
    expect(light.dataset.ready).toBeUndefined();
    fireEvent.seeked(light);
    expect(light.dataset.ready).toBe("true");
    expect(container.querySelectorAll("video")).toHaveLength(1);
  });
});
