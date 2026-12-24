import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "framer-motion";
import { useIsDark } from "../../theme/ThemeProvider";
import { useLanguage } from "../../context/LanguageContext";
import { Orbit } from "../landing/Orbit";
import { mediaUrl } from "./media";

/** The film on the right of the hero (`hero-dark` / `hero-light`), in a 16:9 frame whose edges melt
 * into the page and whose light falls on the sky around it. It starts and ends on its still
 * (`hero-poster-*`), which stands in while it loads, when motion is reduced or if it cannot play.
 * It rests off screen and in a hidden tab, and a theme change carries on from the same moment.
 * Pressing the film pauses it. Without any media the page draws a scene of its own. */
export function HeroMedia({ paused, onPause, className = "" }: { paused: boolean; onPause: (paused: boolean) => void; className?: string }) {
  const { t } = useLanguage();
  const dark = useIsDark();
  const reduced = useReducedMotion() ?? false;
  const video = useRef<HTMLVideoElement>(null);
  const glow = useRef<HTMLCanvasElement>(null);
  const moment = useRef(0);
  // The film that has its right frame ready, and the film that could not play.
  const [ready, setReady] = useState<string>();
  const [failed, setFailed] = useState<string>();
  const poster = mediaUrl("hero-poster", dark);
  const films = ["webm", "mp4"].flatMap((format) => {
    const src = mediaUrl("hero", dark, [format]);
    return src ? [{ src, type: `video/${format}` }] : [];
  });
  const id = films[0]?.src;
  const playable = films.length > 0 && failed !== id && !reduced;

  /** Lays the picture's own colours, a few pixels wide, on the sky behind it. */
  const shine = (picture: CanvasImageSource, strength: number) => {
    const pen = glow.current?.getContext("2d");
    if (!pen) return;
    pen.globalAlpha = strength;
    pen.drawImage(picture, 0, 0, pen.canvas.width, pen.canvas.height);
  };

  useEffect(() => {
    const film = video.current;
    if (!film || !playable) return;
    film.defaultMuted = true; // React leaves out the attribute that lets a phone play it unasked
    let visible = false;
    let frame = 0;
    const sync = () => {
      // A browser that refuses to autoplay leaves the still in place.
      if (visible && !document.hidden && !paused) void film.play().catch(() => undefined);
      else film.pause();
    };
    const follow = () => {
      shine(film, 0.14);
      frame = film.requestVideoFrameCallback(follow);
    };
    if ("requestVideoFrameCallback" in film) frame = film.requestVideoFrameCallback(follow);
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    observer.observe(film);
    document.addEventListener("visibilitychange", sync);
    return () => {
      moment.current = film.currentTime;
      film.pause();
      if (frame) film.cancelVideoFrameCallback(frame);
      observer.disconnect();
      document.removeEventListener("visibilitychange", sync);
    };
  }, [playable, paused, dark]);

  const drawn = !playable && !poster;

  return (
    <div className={`${drawn ? "" : "hero-film"} relative aspect-video ${className}`}>
      {drawn ? (
        <Orbit still={paused || reduced} className="h-full w-full" />
      ) : (
        <canvas ref={glow} width={16} height={9} aria-hidden="true" className="film-glow" />
      )}
      <div className="melt absolute inset-0">
        {poster && (
          <img key={poster} src={poster} alt="VentureForgeAI: Imagine. Engineer. Venture Beyond." width={1920} height={1080} onLoad={(e) => shine(e.currentTarget, 1)} className={`absolute inset-0 h-full w-full object-cover ${moment.current > 0 && playable ? "film-late" : ""}`} />
        )}
        {playable && (
          <video
            key={id}
            ref={video}
            muted
            loop
            playsInline
            disablePictureInPicture
            preload="auto"
            width={1920}
            height={1080}
            aria-hidden="true"
            data-ready={ready === id || undefined}
            onTimeUpdate={(e) => {
              moment.current = e.currentTarget.currentTime;
            }}
            onLoadedMetadata={(e) => {
              if (moment.current > 0) e.currentTarget.currentTime = moment.current;
            }}
            onLoadedData={(e) => !e.currentTarget.seeking && setReady(id)}
            onSeeked={() => setReady(id)}
            className="film absolute inset-0 h-full w-full object-cover"
          >
            {films.map((film, i) => (
              // The browser tries them in order, so only the last one failing means there is no film.
              <source key={film.src} {...film} onError={i === films.length - 1 ? () => setFailed(id) : undefined} />
            ))}
          </video>
        )}
      </div>
      {!reduced && (
        <button type="button" onClick={() => onPause(!paused)} aria-label={t(paused ? "Play motion" : "Pause motion")} className="absolute inset-[8%] rounded-[2rem]" />
      )}
    </div>
  );
}
