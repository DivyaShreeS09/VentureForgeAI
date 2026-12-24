import { Icon } from "./Icon";

export interface ChoiceCardProps {
  label: string;
  selected: boolean;
  onSelect: () => void;
  mode?: "single" | "multi";
  icon?: string;
}

/** One answer to a question. A round mark means one answer, a square one means several. */
export function ChoiceCard({ label, selected, onSelect, mode = "single", icon }: ChoiceCardProps) {
  return (
    <button
      type="button"
      role={mode === "multi" ? "checkbox" : "radio"}
      aria-checked={selected}
      onClick={onSelect}
      className={[
        "group flex min-h-[60px] w-full items-center gap-3 rounded-forge-lg border px-3 py-2 text-left text-forge-2 font-medium",
        "transition duration-200 motion-safe:active:scale-[.98]",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-forge-accent",
        selected
          ? "lit-panel border-forge-accent bg-forge-accent-2/[.16] text-forge-text shadow-forge-1"
          : "border-forge-text/[.16] bg-forge-surface-1 text-forge-text-secondary hover:border-forge-accent/60 hover:text-forge-text",
      ].join(" ")}
    >
      {icon && (
        <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-full transition-colors ${selected ? "metal-gold" : "icon-seat"}`}>
          <Icon name={icon} />
        </span>
      )}
      <span className="min-w-0 flex-1">{label}</span>
      <span aria-hidden="true" className={`grid h-5 w-5 shrink-0 place-items-center border-2 ${mode === "multi" ? "rounded-[5px]" : "rounded-full"} ${selected ? "border-forge-accent bg-forge-accent text-forge-surface-1" : "border-forge-text/30"}`}>
        {selected && <svg viewBox="0 0 12 12" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.4"><path d="M2 6.5 5 9l5-6" /></svg>}
      </span>
    </button>
  );
}
