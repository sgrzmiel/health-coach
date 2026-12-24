import { t, LOCALE } from "./i18n";
import { useEffect, useId, useRef, useState } from "react";
import { shortDate } from "./format";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

/** 270-degree gauge. `band` marks a target range on the same scale; unknown is a dotted track. */
export function Dial({ value, max, color, size = 104, stroke = 9, band, label, children }: {
  value: number | null; max: number; color: string; size?: number; stroke?: number; band?: [number, number] | null; label: string; children?: React.ReactNode;
}) {
  const id = useId();
  const r = 50 - (stroke + 8) / 2;
  const frac = value == null ? null : clamp01(value / max);
  const common = { cx: 50, cy: 50, fill: "none", pathLength: 100 } as const;
  return (
    <div className="dial" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${value ?? t("brak danych")}${band ? `, ${t("cel {low} do {high}", { low: band[0], high: band[1] })}` : ""}`}>
      <svg viewBox="0 0 100 100">
        <g transform="rotate(135 50 50)" strokeLinecap="round">
          <circle {...common} r={r} stroke={color} strokeWidth={frac == null ? 1.6 : stroke} opacity={frac == null ? 0.55 : 0.17}
            strokeDasharray={frac == null ? "0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 2.6 0.1 100" : "75 100"} />
          {!!frac && (
            <>
              <linearGradient id={id} x1="0" y1="1" x2="1" y2="0">
                <stop offset="0" style={{ stopColor: color }} />
                <stop offset="1" style={{ stopColor: `color-mix(in srgb, ${color} 66%, white)` }} />
              </linearGradient>
              <circle {...common} r={r} stroke={`url(#${id})`} strokeWidth={stroke} strokeDasharray={`${Math.max(0.4, frac * 75)} 100`} className="ring-arc" />
            </>
          )}
          {band && <circle {...common} r={r + stroke / 2 + 2.6} stroke="var(--text)" opacity="0.75" strokeWidth="2.2" strokeLinecap="butt"
            strokeDasharray={`${clamp01((band[1] - band[0]) / max) * 75} 100`} strokeDashoffset={-clamp01(band[0] / max) * 75} />}
        </g>
      </svg>
      <div>{children}</div>
    </div>
  );
}

/** Single progress ring for goals and summaries. */
export function ProgressRing({ value, color, size = 64, stroke = 7, label, children }: {
  value: number | null; color: string; size?: number; stroke?: number; label: string; children?: React.ReactNode;
}) {
  const r = (size - stroke) / 2;
  const frac = value == null ? null : clamp01(value);
  return (
    <div className="pring" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${frac == null ? t("brak danych") : `${Math.round(frac * 100)}%`}`}>
      <svg width={size} height={size}>
        <g transform={`rotate(-90 ${size / 2} ${size / 2})`} fill="none" strokeLinecap="round">
          <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={frac == null ? 2 : stroke} opacity={frac == null ? 0.5 : 0.18}
            strokeDasharray={frac == null ? "0.1 6" : undefined} />
          {!!frac && <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={stroke} pathLength={100}
            strokeDasharray={`${Math.max(0.6, frac * 100)} 100`} className="ring-arc" />}
        </g>
      </svg>
      <div>{children}</div>
    </div>
  );
}

/** Eaten against budget, with the burn forecast drawn as an honest range. */
export function BudgetBar({ eaten, budget, burn, low, high }: { eaten: number | null; budget: number | null; burn: number | null; low: number | null; high: number | null }) {
  const max = Math.max(high ?? burn ?? 0, budget ?? 0, eaten ?? 0, 2000) * 1.06;
  const pct = (v: number) => `${clamp01(v / max) * 100}%`;
  return (
    <div className="budget" role="img" aria-label={t("Zjedzone {eaten} z budżetu {budget} kcal", { eaten: eaten ?? t("nieznane"), budget: budget ?? t("nieznanego") })}>
      <div className="budget-track">
        {!!eaten && <i className="budget-fill" style={{ width: pct(eaten) }} />}
      </div>
      {low != null && high != null && <i className="budget-range" style={{ left: pct(low), width: `${clamp01((high - low) / max) * 100}%` }} />}
      {burn != null && <i className="budget-burn" style={{ left: pct(burn) }} />}
      {budget != null && <i className="budget-mark" style={{ left: pct(budget) }} />}
    </div>
  );
}

export function Meter({ value, max, color, label }: { value: number | null; max: number; color: string; label: string }) {
  return (
    <div className="meter" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={value ?? 0}>
      <i style={{ width: `${Math.min(100, ((value ?? 0) / (max || 1)) * 100)}%`, background: color }} />
    </div>
  );
}

export function Sparkline({ values, color, height = 34 }: { values: (number | null)[]; color: string; height?: number }) {
  const known = values.filter((v): v is number => v != null);
  if (known.length < 2) return <div className="spark-empty" style={{ height }}>{t("za mało danych")}</div>;
  const min = Math.min(...known), span = Math.max(...known) - min || 1;
  const pts: [number, number][] = [];
  values.forEach((v, i) => { if (v != null) pts.push([(i / (values.length - 1)) * 96 + 2, 28 - ((v - min) / span) * 24]); });
  const [lx, ly] = pts[pts.length - 1];
  return (
    <div className="spark" style={{ height }} aria-hidden>
      <svg viewBox="0 0 100 32" preserveAspectRatio="none">
        <polyline points={pts.map((p) => p.join(",")).join(" ")} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
      </svg>
      <i style={{ left: `${lx}%`, top: `${(ly / 32) * 100}%`, background: color }} />
    </div>
  );
}

export interface RefLine { value: number; label: string }

export interface Series {
  name: string; color: string; kind: "line" | "bar" | "dot";
  values: (number | null)[]; faded?: boolean[]; format: (v: number) => string; area?: boolean; marks?: boolean; colors?: (string | undefined)[];
}

function niceTicks(min: number, max: number, count = 4) {
  const span = max - min || 1;
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)!;
  const out: number[] = [];
  for (let v = Math.floor(min / step) * step; v < max + step; v += step) out.push(Math.round(v * 100) / 100);
  return out;
}

/** One y-axis, shared by every series. Drag or hover for values. */
export function TimeChart({ dates, series, height = 190, refLine, refLines, refBand, zero = false, fitRef = false, label }: {
  dates: string[]; series: Series[]; height?: number; refLine?: RefLine | null; refLines?: RefLine[];
  /** Reference range drawn behind the data; an open end (null) reaches the plot edge. */
  refBand?: { low: number | null; high: number | null; label: string } | null; zero?: boolean; fitRef?: boolean; label: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const gradient = useId();
  const [w, setW] = useState(340);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width || 340));
    ro.observe(ref.current!);
    return () => ro.disconnect();
  }, []);

  const all = series.flatMap((s) => s.values).filter((v): v is number => v != null);
  if (!all.length) return <div ref={ref} className="chart-empty">{t("Brak danych w tym okresie")}</div>;
  const lines = [...(refLine ? [refLine] : []), ...(refLines ?? [])];
  const bounds = [refBand?.low, refBand?.high].filter((v): v is number => v != null);
  const extra = [...(fitRef || zero ? lines.map((l) => l.value) : []), ...bounds];
  // a one-sided range ("up to 190") still needs a visible band on its open side
  if (bounds.length === 1) {
    const pad = (Math.max(...all, bounds[0]) - Math.min(...all, bounds[0])) * 0.3 || Math.abs(bounds[0]) * 0.1;
    extra.push(refBand!.low == null ? Math.max(0, bounds[0] - pad) : bounds[0] + pad);
  }
  const lo = zero ? 0 : Math.min(...all, ...extra), hi = Math.max(...all, ...extra);
  const ticks = niceTicks(lo, hi);
  const min = ticks[0], max = ticks[ticks.length - 1];
  const left = 40, right = 6, top = 8, bottom = 20;
  const n = dates.length;
  const hasBars = series.some((s) => s.kind === "bar");
  const inset = hasBars || n > 1 ? 0 : (w - left - right) / 2;
  const slot = (w - left - right) / Math.max(1, hasBars ? n : n - 1);
  const x = (i: number) => left + inset + i * slot + (hasBars ? slot / 2 : 0);
  const y = (v: number) => top + (1 - (v - min) / (max - min || 1)) * (height - top - bottom);
  const barW = Math.max(1.5, Math.min(16, slot - 2));

  const move = (e: React.PointerEvent) => {
    const px = e.clientX - ref.current!.getBoundingClientRect().left - left - (hasBars ? slot / 2 : 0);
    setHover(Math.max(0, Math.min(n - 1, Math.round(px / slot))));
  };
  const labels = n > 2 ? [0, Math.floor((n - 1) / 2), n - 1] : n === 2 ? [0, 1] : [0];

  return (
    <div ref={ref} className="chart" onPointerMove={move} onPointerDown={move} onPointerLeave={() => setHover(null)}>
      <svg width={w} height={height} role="img" aria-label={label}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={left} x2={w - right} y1={y(v)} y2={y(v)} className="grid" />
            <text x={left - 6} y={y(v) + 3.5} textAnchor="end" className="axis">{v.toLocaleString(LOCALE)}</text>
          </g>
        ))}
        {refBand && (() => {
          const y1 = y(Math.min(max, refBand.high ?? max)), y2 = y(Math.max(min, refBand.low ?? min));
          return (
            <g>
              <rect x={left} width={w - left - right} y={y1} height={Math.max(2, y2 - y1)} className="refband" />
              <text x={w - right - 4} y={y1 + 12} textAnchor="end" className="axis reflabel">{refBand.label}</text>
            </g>
          );
        })()}
        {lines.filter((l) => l.value >= min && l.value <= max).map((l) => (
          <g key={l.label}>
            <line x1={left} x2={w - right} y1={y(l.value)} y2={y(l.value)} className="refline" />
            <text x={w - right} y={y(l.value) - 5} textAnchor="end" className="axis reflabel">{l.label}</text>
          </g>
        ))}
        {series.map((s) => {
          if (s.kind === "bar")
            return s.values.map((v, i) => {
              if (v == null) return null;
              const h = Math.max(0, y(min) - y(v)), r = Math.min(4, barW / 2, h);
              const x0 = x(i) - barW / 2;
              return <path key={s.name + i} fill={s.colors?.[i] ?? s.color} opacity={s.faded?.[i] ? 0.3 : 1}
                d={`M${x0} ${y(min)}v${-(h - r)}q0 ${-r} ${r} ${-r}h${barW - 2 * r}q${r} 0 ${r} ${r}v${h - r}z`} />;
            });
          if (s.kind === "dot")
            return s.values.map((v, i) => v != null && <circle key={s.name + i} cx={x(i)} cy={y(v)} r={n > 100 ? 1.6 : 2.6} fill={s.color} />);
          let pen = false;
          const d = s.values.map((v, i) => {
            if (v == null) return "";
            const cmd = `${pen ? "L" : "M"}${x(i)} ${y(v)}`;
            pen = true;
            return cmd;
          }).join(" ");
          const known = s.values.flatMap((v, i) => (v == null ? [] : [i]));
          return (
            <g key={s.name}>
              {s.area && known.length > 1 && (
                <>
                  <linearGradient id={`${gradient}area`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" style={{ stopColor: s.color, stopOpacity: 0.24 }} />
                    <stop offset="1" style={{ stopColor: s.color, stopOpacity: 0 }} />
                  </linearGradient>
                  <path fill={`url(#${gradient}area)`} d={`M${x(known[0])} ${y(min)}${known.map((i) => `L${x(i)} ${y(s.values[i]!)}`).join("")}L${x(known[known.length - 1])} ${y(min)}z`} />
                </>
              )}
              <path d={d} fill="none" stroke={s.color} strokeWidth="2.25" strokeLinejoin="round" strokeLinecap="round" />
              {(known.length < 8 || s.marks) && known.map((i) => <circle key={i} cx={x(i)} cy={y(s.values[i]!)} r="3.5" fill={s.color} stroke="var(--card)" strokeWidth="1.5" />)}
            </g>
          );
        })}
        {labels.map((i, k) => (
          <text key={i} x={x(i)} y={height - 4} className="axis" textAnchor={k === 0 ? "start" : k === labels.length - 1 ? "end" : "middle"}>{shortDate(dates[i])}</text>
        ))}
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={top} y2={height - bottom} className="crosshair" />}
      </svg>
      {hover != null && (
        <div className="tip" style={{ left: Math.max(left, Math.min(w - 150, x(hover) - 70)) }}>
          <b>{shortDate(dates[hover])}</b>
          {series.map((s) => (
            <span key={s.name}>
              <i style={{ background: s.colors?.[hover] ?? s.color }} />{s.name}
              <em>{s.values[hover] == null ? t("brak") : s.format(s.values[hover]!)}{s.faded?.[hover] && s.values[hover] != null ? t(" (niepełny)") : ""}</em>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export const Legend = ({ items }: { items: { name: string; color: string; dot?: boolean }[] }) => (
  <div className="legend">{items.map((s) => <span key={s.name}><i className={s.dot ? "dot" : ""} style={{ background: s.color }} />{s.name}</span>)}</div>
);
