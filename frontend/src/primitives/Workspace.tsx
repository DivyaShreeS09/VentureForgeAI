import { useEffect, useRef, type ReactNode } from "react";
import { Orb } from "../components/brand/Orb";
import { useLanguage } from "../context/LanguageContext";
import { Icon, type IconName } from "./Icon";

export interface NavItem {
  id: string;
  label: string;
  icon?: string;
}

/** On a phone the tabs are a scrolling row: keeps the chosen one in sight. */
export function useChosenTabInView(chosen: string) {
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = list.current;
    const tab = row?.querySelector('[aria-selected="true"]');
    if (row && tab) row.scrollLeft += tab.getBoundingClientRect().left - row.getBoundingClientRect().left - 16;
  }, [chosen]);
  return list;
}

/** The workspaces of a venture, as one row of tabs that scrolls sideways when it must. */
export function WorkspaceTabs({ label, items, value, onChange }: { label: string; items: NavItem[]; value: string; onChange: (id: string) => void }) {
  const list = useChosenTabInView(value);
  return (
    <div ref={list} role="tablist" aria-label={label} className="flex min-w-0 gap-1 overflow-x-auto [scrollbar-width:none]">
      {items.map((item) => {
        const active = item.id === value;
        return (
          <button
            key={item.id}
            role="tab"
            id={`tab-${item.id}`}
            aria-selected={active}
            aria-controls={`panel-${item.id}`}
            type="button"
            onClick={() => onChange(item.id)}
            className={`relative flex min-h-[56px] shrink-0 items-center gap-2 px-3 text-forge-2 transition-colors after:absolute after:inset-x-2 after:bottom-0 after:h-[3px] after:rounded-t-full after:transition-opacity ${
              active ? "font-semibold text-forge-text after:bg-[image:var(--metal-gold)]" : "text-forge-text-secondary after:opacity-0 hover:text-forge-text"
            }`}
          >
            {item.icon && <Icon name={item.icon} className={`h-5 w-5 ${active ? "text-forge-accent" : ""}`} />}
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

/** Pick one of a few options in place; used instead of a dropdown when there are only a few. */
export function Segmented({ label, options, value, onChange }: { label: string; options: { id: string; label: string; disabled?: boolean }[]; value: string; onChange: (id: string) => void }) {
  return (
    <div role="group" aria-label={label} className="metal-panel inline-flex max-w-full flex-wrap rounded-forge-md p-1">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === value}
          disabled={o.disabled}
          onClick={() => onChange(o.id)}
          className={`min-h-[40px] rounded-[9px] px-4 text-forge-1 font-medium transition-colors first-letter:uppercase disabled:opacity-50 ${o.id === value ? "metal-gold" : "text-forge-text-secondary hover:text-forge-text"}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** A number that came from the venture's own records, with what it counts. */
export function Stat({ value, label }: { value: ReactNode; label: string }) {
  return (
    <div className="min-w-[7rem] flex-1 rounded-forge-md metal-panel px-4 py-3">
      <p className="text-forge-1 text-forge-text-tertiary">{label}</p>
      <p className="mt-1 text-forge-5 font-semibold leading-none tabular-nums text-forge-text">{value}</p>
    </div>
  );
}

/** One headline figure inside a <dl>, with an optional line saying what it means. */
export function Figure({ label, value, note, tone = "text-forge-text" }: { label: string; value: ReactNode; note?: string; tone?: string }) {
  return (
    <div className="min-w-0 rounded-forge-lg metal-panel px-4 py-4">
      <dt className="text-forge-1 text-forge-text-tertiary">{label}</dt>
      <dd className={`mt-1 truncate text-forge-5 font-semibold tabular-nums leading-tight ${tone}`}>{value}</dd>
      {note && <dd className="mt-0.5 text-forge-1 text-forge-text-tertiary">{note}</dd>}
    </div>
  );
}

/** A short status next to a title. The word always carries the meaning; colour only backs it up. */
export function Pill({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "good" | "warn" }) {
  const tones = {
    neutral: "border-forge-text/[.12] text-forge-text-secondary",
    good: "border-forge-confirmed/50 text-forge-confirmed",
    warn: "border-forge-accent/60 text-forge-accent",
  };
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-forge-1 ${tones[tone]}`}>{children}</span>;
}

export function PageHeader({ eyebrow, title, actions, children }: { eyebrow?: string; title: string; actions?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        {eyebrow && <p className="text-forge-1 font-semibold uppercase tracking-[0.14em] text-forge-gold">{eyebrow}</p>}
        <h1 className="mt-1 pb-1 text-balance sm:truncate text-forge-6 font-bold tracking-tight text-forge-text first-letter:uppercase">{title}</h1>
        {children}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

/** Shown while a page or panel fetches its records. */
export function Loading() {
  const { t } = useLanguage();
  return (
    <p role="status" className="flex items-center gap-3 py-6 text-forge-2 text-forge-text-tertiary">
      <Orb className="h-9 w-9" busy />
      {t("Loading…")}
    </p>
  );
}

/** What to show when a list has nothing yet: why, and the one next step if there is one. */
export function EmptyState({ icon, children, action }: { icon?: IconName; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="metal-panel rounded-forge-lg px-4 py-8 text-center text-forge-2 text-forge-text-secondary">
      {icon && <span className="icon-seat mx-auto mb-3 grid h-12 w-12 place-items-center rounded-forge-md"><Icon name={icon} className="h-6 w-6" /></span>}
      <p>{children}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

/** A titled surface that groups one job on a workspace page. */
export function Panel({ title, heading: Heading = "h3", aside, children, className = "" }: { title?: string; heading?: "h2" | "h3"; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-forge-lg metal-panel p-5 ${className}`}>
      {(title || aside) && (
        <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title && <Heading className="text-forge-3 font-semibold text-forge-text">{title}</Heading>}
          {aside}
        </header>
      )}
      {children}
    </section>
  );
}

/** A panel that opens and closes, for the side rails of the studios. */
export function Fold({ title, open = false, children }: { title: string; open?: boolean; children: ReactNode }) {
  return (
    <details open={open} className="rounded-forge-md metal-panel px-4">
      <summary className="min-h-[44px] cursor-pointer py-3 text-forge-2 font-semibold text-forge-text">{title}</summary>
      <div className="space-y-2 pb-4">{children}</div>
    </details>
  );
}

const METER_TONES = ["bg-[var(--chart-1)]", "bg-[var(--chart-2)]", "bg-[var(--chart-3)]", "bg-[var(--chart-4)]"];

/** Parts of a whole as one bar. The legend states every value, so colour is never the only cue. */
export function Meter({ label, parts }: { label: string; parts: { label: string; value: number; display: string }[] }) {
  const total = parts.reduce((sum, p) => sum + Math.max(p.value, 0), 0);
  return (
    <figure aria-label={label}>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-forge-text/[.08]">
        {total > 0 && parts.map((p, i) => <div key={p.label} className={METER_TONES[i % METER_TONES.length]} style={{ width: `${(Math.max(p.value, 0) / total) * 100}%` }} />)}
      </div>
      <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-forge-1 text-forge-text-secondary">
        {parts.map((p, i) => (
          <span key={p.label} className="inline-flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-full ${METER_TONES[i % METER_TONES.length]}`} aria-hidden="true" />
            {p.label} <span className="text-forge-text">{p.display}</span>
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
