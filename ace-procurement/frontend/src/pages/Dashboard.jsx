import { useEffect, useState } from "react";
import { api } from "../api.js";
import Icon from "../icons.jsx";
import { useLanguage, useT } from "../i18n.js";

const money = (n) => (n === null || n === undefined
  ? "—"
  : `৳ ${Number(n).toLocaleString("en-BD", { maximumFractionDigits: 0 })}`);

function Kpi({ label, value, note, tone, icon, color }) {
  const t = useT();
  return (
    <div className="kpi">
      <div className="kpi-top">
        <span className={`kpi-icon ${color}`}><Icon name={icon} size={17} /></span>
        <span className="kpi-label">{t(label)}</span>
      </div>
      <strong className="kpi-value">{value}</strong>
      {note && <span className={`kpi-note ${tone || ""}`}>{t(note)}</span>}
    </div>
  );
}

function DemandChart({ actual, next }) {
  const language = useLanguage();
  const t = useT();
  const W = 560, H = 230, P = { l: 42, r: 18, t: 18, b: 32 };
  const pts = actual.map((a) => ({
    label: new Date(2000, Number(a.month.slice(5)) - 1, 1)
      .toLocaleString(language === "bn" ? "bn-BD" : "en", { month: "short" }),
    v: a.quantity,
  }));
  const all = [...pts, { label: t("next"), v: next.forecast, forecast: true }];
  const max = Math.max(...all.map((p) => p.v), 1) * 1.12;
  const x = (i) => P.l + ((W - P.l - P.r) * i) / Math.max(all.length - 1, 1);
  const y = (v) => P.t + (H - P.t - P.b) * (1 - v / max);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.v)}`).join(" ");
  const last = pts.length - 1;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label={t("Monthly demand and next-month forecast")}>
      {[0, 1 / 3, 2 / 3, 1].map((f) => (
        <g key={f}>
          <line x1={P.l} x2={W - P.r} y1={y(max * f)} y2={y(max * f)} className="grid-line" strokeDasharray="3 4" />
          <text x={P.l - 8} y={y(max * f) + 4} textAnchor="end" className="axis">{Math.round(max * f)}</text>
        </g>
      ))}
      {all.map((p, i) => (
        <text key={i} x={x(i)} y={H - 10} textAnchor="middle" className="axis">{p.label}</text>
      ))}
      {last >= 0 && <path d={`M${x(last)},${y(pts[last].v)} L${x(all.length - 1)},${y(next.forecast)}`}
                          className="line-forecast" fill="none" />}
      <path d={line} className="line-actual" fill="none" />
      {pts.map((p, i) => <circle key={i} cx={x(i)} cy={y(p.v)} r="4" className="dot" />)}
      <circle cx={x(all.length - 1)} cy={y(next.forecast)} r="5" className="dot forecast" />
    </svg>
  );
}

export default function Dashboard({ onNavigate, canPlan = true }) {
  const t = useT();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => { api("/dashboard/").then(setData).catch((e) => setError(e.message)); }, []);

  if (error) return <p className="err box">{error}</p>;
  if (!data) return <p className="muted">{t("Loading…")}</p>;

  const { kpis, demand, alerts, recent_purchases: recent } = data;
  const change = kpis.spend_change_pct;

  return (
    <div className="dashboard-page">
      <div className="kpis">
        <Kpi icon="card" color="blue" label="Total spend (last 6 months)" value={money(kpis.total_spend)}
             note={change === null ? "no earlier period to compare" : `${change > 0 ? "↗" : "↘"} ${Math.abs(change)}% ${t("vs previous 6 months")}`}
             tone={change === null ? "" : change > 0 ? "up" : "down"} />
        <Kpi icon="alert" color="red" label="Items at risk" value={kpis.items_at_risk}
             note={`${kpis.shortage_items} ${t("shortage risk")}`} tone={kpis.shortage_items ? "down" : "up"} />
        <Kpi icon="cart" color="purple" label="Purchase records" value={kpis.purchase_records} note="last 6 months" />
        <Kpi icon="box" color="green" label="Active suppliers" value={kpis.active_suppliers} note={`${kpis.items_tracked} ${t("items tracked")}`} />
      </div>

      <div className="dashboard-grid">
        <section className="card chart-card">
          <div className="card-head">
            <div><h3>{t("Demand and forecast")}</h3><p className="muted">{t("Monthly consumption across your tracked items")}</p></div>
            <div className="legend"><span><i className="dot-sample actual" />{t("Actual")}</span><span><i className="dot-sample forecast" />{t("Forecast")}</span></div>
          </div>
          {demand.actual.length
            ? <DemandChart actual={demand.actual} next={demand.next_month} />
            : <p className="empty-state">{t("No consumption history yet. Record consumption under Transactions to see demand trends.")}</p>}
        </section>

        <section className="card alerts-card">
          <div className="card-head">
            <div><h3>{t("Alerts")}</h3><p className="muted">{t("Items that may need attention")}</p></div>
            <span className="count">{alerts.length}</span>
          </div>
          {alerts.length === 0 && <p className="empty-state">{t("No alerts right now.")}</p>}
          {alerts.map((a, i) => (
            <div className="alert-row" key={i}>
              <span className={`alert-dot ${a.severity}`} />
              <div><strong>{a.title}</strong><p className="muted">{a.detail}</p></div>
            </div>
          ))}
          {canPlan && <button className="text-action" onClick={() => onNavigate?.("planning")}>
            {t("Review recommendations")} <span aria-hidden="true">→</span>
          </button>}
        </section>
      </div>

      <section className="card recent-card">
        <div className="card-head">
          <div><h3>{t("Recent purchases")}</h3><p className="muted">{t("Latest purchase records in your organization")}</p></div>
          <button className="text-action" onClick={() => onNavigate?.("transactions")}>
            {t("View all records")} <span aria-hidden="true">→</span>
          </button>
        </div>
        <table>
          <thead><tr><th>{t("DATE")}</th><th>{t("ITEM")}</th><th>{t("SUPPLIER")}</th><th className="num">{t("QTY")}</th><th className="num">{t("TOTAL")}</th></tr></thead>
          <tbody>
            {recent.map((r) => (
              <tr key={r.id}><td>{r.date}</td><td><strong>{r.item}</strong></td><td>{r.supplier || "—"}</td>
                <td className="num">{r.quantity}</td><td className="num">{money(r.total)}</td></tr>
            ))}
            {!recent.length && <tr><td colSpan="5" className="muted">{t("No purchases yet.")}</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}
