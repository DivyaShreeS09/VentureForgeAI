import type { ReactNode } from "react";
import { ApiError } from "../../services/api";

export const inr = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`;

/** Today where the person is, as the YYYY-MM-DD the records use. */
export const today = () => new Date().toLocaleDateString("en-CA");

/** "31 Jan 2027" for a YYYY-MM-DD record date or a full timestamp. */
export const shortDate = (iso: string) => {
  const day = new Date(iso.length > 10 ? iso : `${iso}T00:00`);
  return Number.isNaN(day.getTime()) ? iso : day.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
};

export const inputClass =
  "w-full rounded-forge-sm border border-forge-text/20 bg-forge-surface-1 px-3 py-2 text-forge-2 text-forge-text " +
  "focus:border-forge-accent-2 focus:outline-none disabled:opacity-60";

/** A quiet action: beside a primary button, or many to a row. */
export const quietButton =
  "inline-flex min-h-[44px] items-center justify-center rounded-forge-md metal-silver px-4 text-forge-1 font-medium disabled:opacity-50";

/** The one main action of a panel. */
export const primaryButton =
  "inline-flex min-h-[44px] items-center justify-center rounded-forge-md metal-gold px-5 text-forge-1 font-semibold disabled:opacity-50";

export function Field({
  label,
  hint,
  hideLabel,
  children,
  className,
}: {
  label: string;
  hint?: string;
  /** Keep the label for screen readers when a column heading above already shows it. */
  hideLabel?: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <label className="block">
        <span className={hideLabel ? "sr-only" : "mb-1 block text-forge-1 text-forge-text-secondary"}>{label}</span>
        {children}
      </label>
      {hint && <p className="mt-1 text-forge-1 text-forge-text-tertiary">{hint}</p>}
    </div>
  );
}

/** A number box that keeps what is typed, and reports null when it is empty. */
export function NumberInput({
  label,
  value,
  onChange,
  disabled,
  hint,
  step = "any",
}: {
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  disabled?: boolean;
  hint?: string;
  step?: string;
}) {
  return (
    <Field label={label} hint={hint}>
      <input
        type="number"
        min={0}
        step={step}
        className={inputClass}
        disabled={disabled}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
      />
    </Field>
  );
}

/** The most useful sentence for an error from the API. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    const d = error.detail as unknown;
    if (typeof d === "string") return d;
    if (d && typeof d === "object" && "message" in d) return String((d as { message: unknown }).message);
    if (Array.isArray(d)) return (d as { msg?: string; loc?: (string | number)[] }[]).map(({ msg = "invalid", loc = [] }) => {
      const field = loc.filter((x) => typeof x === "string" && x !== "body").pop();
      const said = msg.replace(/^Value error, /, "");
      return field ? `${String(field).replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())}: ${said}` : said;
    }).join("; ");
  }
  return "Something went wrong. Please try again.";
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "error"; children: ReactNode }) {
  const border = tone === "error" ? "border-forge-risk/60" : tone === "warn" ? "border-forge-accent/60" : "border-forge-text/[.12]";
  return (
    <p role={tone === "error" ? "alert" : "status"} className={`rounded-forge-sm border ${border} px-3 py-2 text-forge-1 text-forge-text-secondary`}>
      {children}
    </p>
  );
}

/** Saves text as a file the user downloads (the figures stay on the user's computer). */
export function downloadText(name: string, text: string, type = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export type CsvCell = string | number | string[] | null | undefined;
export function toCsv(rows: CsvCell[][]): string {
  const cell = (v: CsvCell) => `"${String(Array.isArray(v) ? v.join(" ") : (v ?? "")).replace(/"/g, '""')}"`;
  return rows.map((r) => r.map(cell).join(",")).join("\r\n");
}
