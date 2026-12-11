// Lightweight SVG charts (no chart library needed).
import { useMemo, useRef, useState } from "react";
import { fmt } from "../format.js";

const W = 640;
const PAD = { top: 14, right: 16, bottom: 28, left: 52 };

function niceStep(range, n = 4) {
  const raw = range / n || 1;
  const exp = Math.pow(10, Math.floor(Math.log10(raw)));
  const f = raw / exp;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * exp;
}

/** Rounded axis bounds and tick values covering [lo, hi]. */
function niceScale(lo, hi, n = 4) {
  if (hi === lo) hi = lo + 1;
  const step = niceStep(hi - lo, n);
  const min = Math.floor(lo / step) * step;
  const max = Math.ceil(hi / step) * step;
  const out = [];
  for (let v = min; v <= max + step / 2; v += step) out.push(Math.round(v * 1e6) / 1e6);
  return { min, max, ticks: out };
}

function useHover(count, plotW) {
  const ref = useRef(null);
  const [idx, setIdx] = useState(null);
  const onMove = (e) => {
    const svg = ref.current;
    if (!svg || count === 0) return;
    const rect = svg.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * W - PAD.left;
    const step = count > 1 ? plotW / (count - 1) : plotW;
    const i = Math.round(x / step);
    setIdx(Math.max(0, Math.min(count - 1, i)));
  };
  return { ref, idx, onMove, onLeave: () => setIdx(null) };
}

/**
 * labels: x labels; series: [{name, values, color, dashed}]; band: {lower, upper, color}
 * splitIndex: draws a "forecast" divider before this index.
 */
export function LineChart({ labels, series, band, height = 240, yFormat = (v) => fmt(v), splitIndex, xFormat }) {
  const H = height;
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const { max, min, ticks } = useMemo(() => {
    const all = [];
    series.forEach((s) => s.values.forEach((v) => v !== null && v !== undefined && all.push(Number(v))));
    if (band) band.upper.forEach((v) => v !== null && v !== undefined && all.push(Number(v)));
    if (band) band.lower.forEach((v) => v !== null && v !== undefined && all.push(Number(v)));
    const hi = all.length ? Math.max(...all) : 1;
    const lo = all.length ? Math.min(...all) : 0;
    // start at zero unless the values sit in a narrow band far above it (prices)
    const base = lo > 0 && lo > hi * 0.6 ? lo - (hi - lo) * 0.15 : Math.min(0, lo);
    return niceScale(base, hi);
  }, [series, band]);
  const n = labels.length;
  const x = (i) => PAD.left + (n > 1 ? (plotW * i) / (n - 1) : plotW / 2);
  const y = (v) => PAD.top + plotH - ((v - min) / (max - min || 1)) * plotH;
  const hover = useHover(n, plotW);

  const path = (values) => {
    let d = "";
    values.forEach((v, i) => {
      if (v === null || v === undefined) return;
      d += `${d && values[i - 1] !== null && values[i - 1] !== undefined ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    });
    return d;
  };
  let bandPath = "";
  if (band) {
    const idx = band.upper.map((v, i) => (v === null || v === undefined ? null : i)).filter((i) => i !== null);
    if (idx.length) {
      bandPath = idx.map((i, k) => `${k ? "L" : "M"}${x(i)},${y(band.upper[i])}`).join("") +
        idx.slice().reverse().map((i) => `L${x(i)},${y(band.lower[i])}`).join("") + "Z";
    }
  }
  const every = Math.max(1, Math.ceil(n / 8));
  return (
    <div className="chart">
      <svg ref={hover.ref} viewBox={`0 0 ${W} ${H}`} onMouseMove={hover.onMove} onMouseLeave={hover.onLeave}
        role="img" aria-label={series.map((s) => s.name).join(", ")}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className="grid" />
            <text x={PAD.left - 8} y={y(t) + 4} className="axis" textAnchor="end">{yFormat(t)}</text>
          </g>
        ))}
        {labels.map((l, i) => (i % every === 0 || i === n - 1) && (
          <text key={l + i} x={x(i)} y={H - 8} className="axis" textAnchor="middle">{xFormat ? xFormat(l) : l}</text>
        ))}
        {splitIndex !== undefined && splitIndex > 0 && splitIndex < n && (
          <g>
            <rect x={(x(splitIndex - 1) + x(splitIndex)) / 2} y={PAD.top} width={W - PAD.right - (x(splitIndex - 1) + x(splitIndex)) / 2}
              height={plotH} className="forecast-zone" />
            <text x={(x(splitIndex - 1) + x(splitIndex)) / 2 + 6} y={PAD.top + 12} className="axis">forecast</text>
          </g>
        )}
        {bandPath && <path d={bandPath} fill={band.color || "var(--c1)"} opacity="0.16" />}
        {series.map((s) => (
          <path key={s.name} d={path(s.values)} fill="none" stroke={s.color || "var(--c1)"} strokeWidth="2.2"
            strokeDasharray={s.dashed ? "6 5" : undefined} strokeLinejoin="round" strokeLinecap="round" />
        ))}
        {series.map((s) => s.values.map((v, i) => v !== null && v !== undefined && (s.dots || hover.idx === i) && (
          <circle key={`${s.name}${i}`} cx={x(i)} cy={y(v)} r={hover.idx === i ? 4 : 2.6} fill={s.color || "var(--c1)"} />
        )))}
        {hover.idx !== null && <line x1={x(hover.idx)} x2={x(hover.idx)} y1={PAD.top} y2={PAD.top + plotH} className="hover-line" />}
      </svg>
      {hover.idx !== null && (
        <div className="chart-tip" style={{ left: `${(x(hover.idx) / W) * 100}%` }}>
          <strong>{xFormat ? xFormat(labels[hover.idx]) : labels[hover.idx]}</strong>
          {series.map((s) => s.values[hover.idx] !== null && s.values[hover.idx] !== undefined && (
            <div key={s.name}><span className="swatch" style={{ background: s.color || "var(--c1)" }} />{s.name}: {yFormat(s.values[hover.idx])}</div>
          ))}
          {band && band.upper[hover.idx] !== null && band.upper[hover.idx] !== undefined && (
            <div className="muted">range {yFormat(band.lower[hover.idx])} – {yFormat(band.upper[hover.idx])}</div>
          )}
        </div>
      )}
      <Legend items={series.map((s) => ({ label: s.name, color: s.color || "var(--c1)", dashed: s.dashed }))
        .concat(band ? [{ label: band.label || "80% range", color: band.color || "var(--c1)", area: true }] : [])} />
    </div>
  );
}

export function Legend({ items }) {
  return (
    <div className="legend">
      {items.map((it) => (
        <span key={it.label}>
          <span className={`swatch ${it.dashed ? "dashed" : ""} ${it.area ? "area" : ""}`}
            style={{ background: it.dashed ? "transparent" : it.color, borderColor: it.color }} />
          {it.label}
        </span>
      ))}
    </div>
  );
}

/** Grouped vertical bars. series: [{name, values, color}] */
export function BarChart({ labels, series, height = 240, yFormat = (v) => fmt(v), xFormat }) {
  const H = height;
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const all = series.flatMap((s) => s.values.map(Number));
  const { min, max, ticks } = niceScale(Math.min(0, ...all), Math.max(1, ...all));
  const n = labels.length;
  const group = plotW / Math.max(1, n);
  const bw = Math.max(3, (group * 0.72) / series.length);
  const y = (v) => PAD.top + plotH - ((v - min) / (max - min || 1)) * plotH;
  const [hover, setHover] = useState(null);
  const every = Math.max(1, Math.ceil(n / 12));
  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={series.map((s) => s.name).join(", ")} onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} className={t === 0 && min < 0 ? "grid zero" : "grid"} />
            <text x={PAD.left - 8} y={y(t) + 4} className="axis" textAnchor="end">{yFormat(t)}</text>
          </g>
        ))}
        {labels.map((l, i) => (
          <g key={l + i} onMouseEnter={() => setHover(i)}>
            <rect x={PAD.left + group * i} y={PAD.top} width={group} height={plotH} fill="transparent" />
            {series.map((s, k) => {
              const v = Number(s.values[i] || 0);
              const top = y(Math.max(v, 0));
              const h = Math.abs(y(v) - y(0));
              return <rect key={s.name} x={PAD.left + group * i + (group - bw * series.length) / 2 + k * bw} y={top}
                width={bw - 1.5} height={Math.max(h, 0.5)} rx="2" fill={s.color || "var(--c1)"}
                opacity={hover === null || hover === i ? 1 : 0.55} />;
            })}
            {(i % every === 0) && <text x={PAD.left + group * i + group / 2} y={H - 8} className="axis" textAnchor="middle">{xFormat ? xFormat(l) : l}</text>}
          </g>
        ))}
      </svg>
      {hover !== null && (
        <div className="chart-tip" style={{ left: `${((PAD.left + group * hover + group / 2) / W) * 100}%` }}>
          <strong>{xFormat ? xFormat(labels[hover]) : labels[hover]}</strong>
          {series.map((s) => (
            <div key={s.name}><span className="swatch" style={{ background: s.color || "var(--c1)" }} />{s.name}: {yFormat(s.values[hover])}</div>
          ))}
        </div>
      )}
      <Legend items={series.map((s) => ({ label: s.name, color: s.color || "var(--c1)" }))} />
    </div>
  );
}

export function Donut({ items, size = 170, centerLabel, centerValue }) {
  const total = items.reduce((a, b) => a + Number(b.value || 0), 0) || 1;
  const r = 60;
  const c = 2 * Math.PI * r;
  let offset = 0;
  return (
    <div className="donut-wrap">
      <svg width={size} height={size} viewBox="0 0 160 160" role="img" aria-label="Distribution">
        <circle cx="80" cy="80" r={r} fill="none" stroke="var(--line)" strokeWidth="22" />
        {items.map((it) => {
          const len = (Number(it.value) / total) * c;
          const el = (
            <circle key={it.label} cx="80" cy="80" r={r} fill="none" stroke={it.color} strokeWidth="22"
              strokeDasharray={`${Math.max(len - 1.5, 0)} ${c}`} strokeDashoffset={-offset} transform="rotate(-90 80 80)">
              <title>{`${it.label}: ${it.value}`}</title>
            </circle>
          );
          offset += len;
          return el;
        })}
        {centerValue !== undefined && <text x="80" y="78" textAnchor="middle" className="donut-value">{centerValue}</text>}
        {centerLabel && <text x="80" y="96" textAnchor="middle" className="axis">{centerLabel}</text>}
      </svg>
      <div className="donut-legend">
        {items.map((it) => (
          <div key={it.label}><span className="swatch" style={{ background: it.color }} />{it.label}<b>{it.value}</b></div>
        ))}
      </div>
    </div>
  );
}

/** Horizontal bars for ranked lists. rows: [{label, value, color, note}] */
export function HBars({ rows, format = (v) => fmt(v) }) {
  const max = Math.max(1, ...rows.map((r) => Math.abs(Number(r.value))));
  return (
    <div className="hbars">
      {rows.map((r) => (
        <div className="hbar" key={r.label}>
          <div className="hbar-label">{r.label}</div>
          <div className="hbar-track">
            <div className="hbar-fill" style={{ width: `${(Math.abs(Number(r.value)) / max) * 100}%`, background: r.color || "var(--c1)" }} />
          </div>
          <div className="hbar-value">{format(r.value)}{r.note && <span className="muted"> {r.note}</span>}</div>
        </div>
      ))}
    </div>
  );
}

/** Small trend line for tables. */
export function Sparkline({ values, width = 90, height = 26, color = "var(--c1)" }) {
  const v = values.map(Number);
  if (v.length < 2) return null;
  const max = Math.max(...v);
  const min = Math.min(...v);
  const pts = v.map((p, i) => `${(i / (v.length - 1)) * width},${height - 2 - ((p - min) / (max - min || 1)) * (height - 4)}`);
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <polyline points={pts.join(" ")} fill="none" stroke={color} strokeWidth="1.6" strokeLinejoin="round" />
    </svg>
  );
}

/** Progress meter (0-100+). */
export function Meter({ value, tone }) {
  const v = Math.max(0, Number(value || 0));
  const t = tone || (v >= 100 ? "danger" : v >= 85 ? "warn" : "good");
  return (
    <div className="meter" aria-label={`${v.toFixed(0)}%`}>
      <div className={`meter-fill ${t}`} style={{ width: `${Math.min(100, v)}%` }} />
    </div>
  );
}
