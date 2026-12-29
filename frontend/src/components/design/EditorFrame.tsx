import { useState, type ReactNode } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { quietButton } from "../planning/ui";

interface Props {
  /** Names the toolbar for assistive technology. */
  label: string;
  toolbar: ReactNode;
  left: ReactNode;
  leftLabel: string;
  right: ReactNode;
  /** The drawing surface; it fills the space the two side panels leave. */
  children: ReactNode;
  /** A line or two under the drawing: problems found, sizes. */
  footer?: ReactNode;
}

const side = "space-y-2 lg:min-h-0 lg:overflow-y-auto lg:overscroll-contain lg:pr-1";

/** The frame shared by the three studios. On a desktop it fills the window: tools on top, the
 * library on the left, the drawing in the middle, properties on the right, and only the side
 * panels scroll. On a small screen the drawing comes first and the panels follow it. */
export function EditorFrame({ label, toolbar, left, leftLabel, right, children, footer }: Props) {
  const { t } = useLanguage();
  const [open, setOpen] = useState({ left: true, right: true });
  const toggle = (which: "left" | "right", name: string) => (
    <button type="button" className={`${quietButton} hidden !px-3 lg:inline-flex`} aria-expanded={open[which]} onClick={() => setOpen({ ...open, [which]: !open[which] })}>
      <svg viewBox="0 0 20 16" className="mr-2 h-4 w-5" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <rect x="1" y="1" width="18" height="14" rx="2" />
        <path d={which === "left" ? "M7 1v14" : "M13 1v14"} />
      </svg>
      {name}
    </button>
  );
  const columns = `${open.left ? "17rem " : ""}minmax(0,1fr)${open.right ? " 20rem" : ""}`;
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div role="toolbar" aria-label={label} className="flex flex-wrap items-center gap-2">
        {toggle("left", leftLabel)}
        {toolbar}
        <span className="ml-auto" />
        {toggle("right", t("Properties"))}
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] gap-3 lg:grid-cols-[var(--editor-columns)]" style={{ "--editor-columns": columns } as React.CSSProperties}>
        {open.left && <div role="region" aria-label={leftLabel} className={`order-3 lg:order-1 ${side}`}>{left}</div>}
        <div className="order-1 flex min-h-0 min-w-0 flex-col gap-2 lg:order-2">
          {/* On a phone the tools stand above the drawing: floating over it they hid its top. */}
          <div className="relative h-[62vh] max-sm:flex max-sm:flex-col min-h-[340px] overflow-hidden rounded-forge-lg border border-forge-surface-border lg:h-auto lg:min-h-[260px] lg:flex-1">{children}</div>
          {/* A fixed height, so a new message never resizes the drawing in the middle of a drag. */}
          {footer && <div className="h-12 shrink-0 overflow-y-auto">{footer}</div>}
        </div>
        {open.right && <div role="region" aria-label={t("Properties")} className={`order-2 lg:order-3 ${side}`}>{right}</div>}
      </div>
    </div>
  );
}
