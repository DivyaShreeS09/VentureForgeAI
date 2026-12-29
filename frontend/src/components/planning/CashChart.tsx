import { useState, type PointerEvent } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { inr } from "./ui";

const COLOURS: Record<string, string> = { conservative: "var(--chart-1)", expected: "var(--chart-2)", optimistic: "var(--chart-3)" };
const W = 760;
const H = 300;

/** Round axis values (1, 2 or 5 times a power of ten) that span the data and include zero. */
export function axisTicks(low: number, high: number): number[] {
  const rough = (high - low || 1) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = ([1, 2, 5, 10].find((m) => m * power >= rough) ?? 10) * power;
  const from = Math.floor(low / step);
  const to = Math.ceil(high / step);
  return Array.from({ length: to - from + 1 }, (_, i) => (from + i) * step);
}

/** Month-end cash for each planning scenario, with the zero line marked. Pointing at a month
 * reads out its three figures; the table under the chart holds every exact value. */
export function CashChart({ series, large }: { series: Record<string, number[]>; large?: boolean }) {
  // On paper the chart is half as wide, so its labels are drawn twice as big.
  const PAD = { left: large ? 132 : 72, right: 20, top: 16, bottom: large ? 40 : 30 };
  const size = large ? 22 : 12;
  const { t } = useLanguage();
  const [month, setMonth] = useState<number | null>(null);
  const names = Object.keys(series);
  const all = Object.values(series).flat();
  const months = Math.max(...Object.values(series).map((s) => s.length));
  const ticks = axisTicks(Math.min(0, ...all), Math.max(0, ...all));
  const low = ticks[0];
  const high = ticks[ticks.length - 1];
  const x = (i: number) => PAD.left + (i / Math.max(months - 1, 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + ((high - v) / (high - low || 1)) * (H - PAD.top - PAD.bottom);
  const every = Math.ceil(months / 12);
  const summary = names.map((name) => `${t(name)}: ${inr(series[name][series[name].length - 1])}`).join("; ");

  const point = (e: PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const at = ((e.clientX - box.left) / box.width) * W;
    const i = Math.round(((at - PAD.left) / (W - PAD.left - PAD.right)) * (months - 1));
    setMonth(Math.min(months - 1, Math.max(0, i)));
  };

  return (
    <figure className="relative m-0">
      <figcaption className="mb-2 flex flex-wrap gap-x-5 gap-y-1 text-forge-1 text-forge-text-secondary">
        {names.map((name) => (
          <span key={name} className="flex items-center gap-2 capitalize">
            <span aria-hidden="true" className="inline-block h-0.5 w-5 rounded" style={{ background: COLOURS[name] }} />
            {t(name)}
          </span>
        ))}
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${t("Cash by month")}. ${summary}`} className="w-full touch-pan-y" onPointerMove={point} onPointerLeave={() => setMonth(null)}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} stroke="var(--chart-axis)" strokeOpacity={v === 0 ? 0.8 : 0.18} />
            <text x={PAD.left - 10} y={y(v) + 4} textAnchor="end" fontSize={size} fill="var(--chart-axis)">{inr(v)}</text>
          </g>
        ))}
        {Array.from({ length: months }, (_, i) => i).filter((i) => i % every === 0).map((i) => (
          <text key={i} x={x(i)} y={H - 8} textAnchor="middle" fontSize={size} fill="var(--chart-axis)">{i + 1}</text>
        ))}
        {month !== null && <line x1={x(month)} x2={x(month)} y1={PAD.top} y2={H - PAD.bottom} stroke="var(--chart-axis)" strokeOpacity="0.6" />}
        {names.map((name) => (
          <polyline key={name} fill="none" stroke={COLOURS[name]} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
            points={series[name].map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
        ))}
        {names.map((name) => {
          const i = Math.min(month ?? months - 1, series[name].length - 1);
          return <circle key={name} cx={x(i)} cy={y(series[name][i])} r="4.5" fill={COLOURS[name]} stroke="var(--forge-surface-1)" strokeWidth="2" />;
        })}
      </svg>
      {month !== null && (
        <div aria-hidden="true" className="pointer-events-none absolute top-8 z-10 rounded-forge-md border border-forge-text/[.14] bg-forge-surface-1 px-3 py-2 text-forge-1 shadow-forge-ambient"
          style={month > months / 2 ? { right: `${100 - (x(month) / W) * 100 + 2}%` } : { left: `${(x(month) / W) * 100 + 2}%` }}>
          <p className="font-medium text-forge-text">{t("Month")} {month + 1}</p>
          {names.map((name) => (
            <p key={name} className="flex items-center justify-between gap-4 text-forge-text-secondary">
              <span className="flex items-center gap-2 capitalize"><span className="h-2 w-2 rounded-full" style={{ background: COLOURS[name] }} />{t(name)}</span>
              <span className="tabular-nums text-forge-text">{inr(series[name][Math.min(month, series[name].length - 1)])}</span>
            </p>
          ))}
        </div>
      )}
    </figure>
  );
}
