import { useRef, useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { useIsDark } from "../../theme/ThemeProvider";
import { mediaUrl } from "./media";

/** The part of the 1536x960 screenshot shown before it is opened: left, top and width as fractions
 * of the picture, and the shape of the window onto it. */
export type Crop = readonly [left: number, top: number, width: number, shape: string];

/** A real screen of the application, in the visitor's theme. The part that matters is shown; pressing
 * it opens the whole screen. Nothing is drawn when the picture has not been supplied. */
export function Preview({ name, caption, crop: [left, top, width, shape], className = "" }: { name: string; caption: string; crop: Crop; className?: string }) {
  const { t } = useLanguage();
  const src = mediaUrl(`preview-${name}`, useIsDark());
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  if (!src) return null;
  return (
    <figure className={`preview ${className}`}>
      <button type="button" data-lit onClick={() => { setOpen(true); dialog.current?.showModal(); }} className={`preview-glass lit group relative block w-full overflow-hidden ${shape}`}>
        <img
          src={src} alt={caption} width={1536} height={960} loading="lazy" decoding="async" className="absolute h-auto max-w-none"
          style={{ width: `${100 / width}%`, left: `${(-left / width) * 100}%`, top: 0, transform: `translateY(${-top * 100}%)` }}
        />
        <span className="metal-silver preview-hint absolute bottom-3 right-3 flex items-center gap-2 rounded-full px-3 py-2 text-forge-1 font-medium">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7" /></svg>
          <span>{t("See the whole screen")}</span>
        </span>
      </button>
      <figcaption className="mt-3 px-1 text-forge-1 text-forge-text-tertiary">{caption}</figcaption>
      {/* Escape and the button close it; a press outside the picture is an extra. */}
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/click-events-have-key-events */}
      <dialog ref={dialog} aria-label={caption} onClose={() => setOpen(false)} onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()} className="lightbox">
        {open && (
          <>
            <img src={src} alt={caption} width={1536} height={960} className="mx-auto h-auto max-h-[calc(96dvh-6.5rem)] w-auto max-w-full rounded-[14px]" />
            <div className="flex items-center justify-between gap-4 px-2 pt-3">
              <p className="text-forge-1 text-forge-text-secondary">{caption}</p>
              <button type="button" onClick={() => dialog.current?.close()} className="metal-silver min-h-[44px] rounded-full px-5 text-forge-2 font-medium">{t("Close")}</button>
            </div>
          </>
        )}
      </dialog>
    </figure>
  );
}
