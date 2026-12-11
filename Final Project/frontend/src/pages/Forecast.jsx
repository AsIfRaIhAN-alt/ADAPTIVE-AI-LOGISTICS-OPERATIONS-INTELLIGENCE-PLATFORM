import { useEffect, useMemo, useState } from "react";
import { download } from "../api.js";
import { LineChart, Sparkline } from "../components/Charts.jsx";
import Icon from "../components/icons.jsx";
import { Badge, Card, Confidence, Empty, ErrorBox, Loading, PageHeader, Tabs, useApi } from "../components/ui.jsx";
import { fmt, money, monthName, pct } from "../format.js";

const METHOD = {
  gradient_boosting: "AI forecast",
  moving_average: "Moving average",
  trend_fallback: "Damped trend (fallback)",
  no_data: "No data",
};

export default function Forecast({ user, params, go }) {
  const { data, error, loading, reload } = useApi("/forecast/");
  const [selected, setSelected] = useState(params.item || null);
  const [q, setQ] = useState("");
  const [view, setView] = useState("forecasts");
  useEffect(() => {
    if (params.item) setSelected(params.item);
  }, [params.item]);
  useEffect(() => {
    if (!selected && data?.items?.length) setSelected(String(data.items[0].id));
  }, [data, selected]);
  const cur = user.organization.currency;
  if (loading && !data) return <Loading label="Running demand and price models…" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const item = data.items.find((i) => String(i.id) === String(selected)) || data.items[0];
  const list = data.items.filter((i) => i.name.toLowerCase().includes(q.toLowerCase()));

  return (
    <>
      <PageHeader title="Demand & price forecasts"
        subtitle="AI forecasts of demand and supplier prices for the next 3 months, with a likely range. New items use a simple average until 6 months of history exist.">
        {user.permissions.includes("import_export") && (
          <button className="btn ghost" onClick={() => download("/export/forecasts/", "forecasts.csv")}><Icon name="download" size={16} /> Export CSV</button>
        )}
      </PageHeader>
      <Tabs tabs={[{ key: "forecasts", label: "Forecasts" }, { key: "accuracy", label: "How accurate were we?" }]} value={view} onChange={setView} />
      {view === "accuracy" && <Accuracy />}
      {view === "forecasts" && (data.items.length === 0 ? <Card><Empty title="No items yet">Add items and record consumption or sales first.</Empty></Card> : (
        <div className="split">
          <Card className="item-list" pad={false}>
            <div className="search block"><Icon name="search" size={15} /><input placeholder="Find item" value={q} onChange={(e) => setQ(e.target.value)} /></div>
            <ul>
              {list.map((i) => {
                const next = i.demand.months[0]?.point ?? 0;
                const last = i.history.values[i.history.values.length - 1] ?? 0;
                const change = last ? ((next / last) - 1) * 100 : null;
                return (
                  <li key={i.id} className={String(i.id) === String(item.id) ? "active" : ""} onClick={() => setSelected(String(i.id))}>
                    <div className="li-main">
                      <strong>{i.name}</strong>
                      <span className="muted small">{fmt(next)} {i.unit} next month{change !== null && ` (${pct(change, 0)})`}</span>
                    </div>
                    <div className="li-side">
                      <Sparkline values={[...i.history.values.slice(-12), ...i.demand.months.map((m) => m.point)]} />
                      {i.price?.alert && <Badge tone={i.price.direction === "increase" ? "danger" : "good"}>{i.price.direction === "increase" ? "price ↑" : "price ↓"}</Badge>}
                    </div>
                  </li>
                );
              })}
            </ul>
          </Card>
          <ItemForecast item={item} cur={cur} go={go} canPlan={user.permissions.includes("recommendations")} />
        </div>
      ))}
    </>
  );
}

function ItemForecast({ item, cur, go, canPlan }) {
  const d = item.demand;
  const chart = useMemo(() => {
    const labels = [...item.history.labels, ...d.months.map((m) => m.month)];
    const h = item.history.values.length;
    const actual = [...item.history.values, ...d.months.map(() => null)];
    const fc = labels.map((_, i) => (i === h - 1 ? item.history.values[h - 1] : null));
    d.months.forEach((m, k) => { fc[h + k] = m.point; });
    const lower = labels.map(() => null);
    const upper = labels.map(() => null);
    d.months.forEach((m, k) => { lower[h + k] = m.low; upper[h + k] = m.high; });
    if (h > 0) { lower[h - 1] = item.history.values[h - 1]; upper[h - 1] = item.history.values[h - 1]; }
    return { labels, actual, fc, lower, upper, split: h };
  }, [item, d]);

  const p = item.price;
  const priceChart = useMemo(() => {
    if (!p || !item.price_history) return null;
    const labels = [...item.price_history.labels, ...p.months.map((m) => m.month)];
    const h = item.price_history.values.length;
    const actual = [...item.price_history.values, ...p.months.map(() => null)];
    const fc = labels.map((_, i) => (i === h - 1 ? item.price_history.values[h - 1] : null));
    const lower = labels.map(() => null);
    const upper = labels.map(() => null);
    p.months.forEach((m, k) => { fc[h + k] = m.price; lower[h + k] = m.low; upper[h + k] = m.high; });
    lower[h - 1] = upper[h - 1] = item.price_history.values[h - 1];
    return { labels, actual, fc, lower, upper, split: h };
  }, [item, p]);

  return (
    <div className="stack">
      <Card title={item.name} subtitle={`${item.category || "Uncategorised"} · stock on hand ${fmt(item.stock, 1)} ${item.unit}`}
        actions={canPlan && <button className="btn ghost sm" onClick={() => go("recommendations", { item: item.id })}>See purchase plan</button>}>
        <div className="chips">
          <Badge tone="info">{METHOD[d.method] || d.method}</Badge>
          <Confidence level={d.confidence} />
          <span className="muted small">{d.history_months} months of history</span>
        </div>
        {item.history.labels.length === 0 ? <Empty title="No demand history yet" /> : (
          <LineChart labels={chart.labels} xFormat={monthName} splitIndex={chart.split}
            series={[{ name: "Actual demand", values: chart.actual, color: "var(--c1)" },
              { name: "Forecast", values: chart.fc, color: "var(--c3)", dashed: true, dots: true }]}
            band={{ lower: chart.lower, upper: chart.upper, color: "var(--c3)" }} />
        )}
        <div className="forecast-table">
          {d.months.map((m) => (
            <div key={m.h} className="fc-cell">
              <span className="muted small">{monthName(m.month)}</span>
              <strong>{fmt(m.point)} {item.unit}</strong>
              <span className="muted small">{fmt(m.low)} – {fmt(m.high)}</span>
            </div>
          ))}
        </div>
        <p className="explain">{d.explanation}</p>
        {d.backtest && d.backtest.points > 0 && (
          <p className="muted small">
            Backtest on the last {d.backtest.points} months: model error {fmt(d.backtest.mae_model, 1)} vs moving-average error {fmt(d.backtest.mae_moving_average, 1)} {item.unit}/month.
          </p>
        )}
      </Card>
      <Card title="Price outlook" subtitle="Average supplier price per month and the next 3 months">
        {!p ? <Empty title="No price data for this item">Add supplier prices to get a price forecast.</Empty> : (
          <>
            <div className="chips">
              <Badge tone={p.direction === "increase" ? "danger" : p.direction === "decrease" ? "good" : "neutral"}>
                {p.direction === "stable" ? "stable" : `${p.direction} ${pct(p.peak_pct)}`}
              </Badge>
              {p.alert && <Badge tone="warn">alert</Badge>}
              <Confidence level={p.confidence} />
              <span className="muted small">{METHOD[p.method]}</span>
            </div>
            {priceChart && (
              <LineChart labels={priceChart.labels} xFormat={monthName} splitIndex={priceChart.split} yFormat={(v) => money(v, cur)}
                series={[{ name: "Average price", values: priceChart.actual, color: "var(--c2)" },
                  { name: "Forecast", values: priceChart.fc, color: "var(--c4)", dashed: true, dots: true }]}
                band={{ lower: priceChart.lower, upper: priceChart.upper, color: "var(--c4)" }} />
            )}
            <div className="forecast-table">
              {p.months.map((m) => (
                <div key={m.h} className="fc-cell">
                  <span className="muted small">{monthName(m.month)}</span>
                  <strong>{money(m.price, cur, 2)}</strong>
                  <span className={m.pct > 0 ? "text-danger small" : "text-good small"}>{pct(m.pct)}</span>
                </div>
              ))}
            </div>
            <p className="explain">{p.explanation} {p.direction === "increase" && p.alert ? "The purchase plan suggests buying earlier." : ""}
              {p.direction === "decrease" && p.alert ? "The purchase plan suggests buying only what is needed now." : ""}</p>
          </>
        )}
      </Card>
      <BuyCalendar cal={item.buy_calendar} />
    </div>
  );
}

function BuyCalendar({ cal }) {
  const now = new Date().getMonth() + 1;
  return (
    <Card title="Best time to buy" subtitle="Typical price in each month compared with the yearly trend">
      {!cal ? <Empty title="Not enough price history">At least 12 months of supplier prices are needed.</Empty> : (
        <>
          <div className="buy-cal">
            {cal.months.map((m) => {
              const v = m.pct;
              const tone = v === null ? "none" : v <= -2 ? "cheap" : v >= 2 ? "dear" : "normal";
              return (
                <div key={m.month} className={`buy-cell ${tone} ${m.month === now ? "now" : ""}`} title={v === null ? "no data" : `${m.name}: ${v > 0 ? "+" : ""}${v}%`}>
                  <span className="buy-month">{m.name}</span>
                  <span className="buy-pct">{v === null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(0)}%`}</span>
                </div>
              );
            })}
          </div>
          <div className="legend"><span><span className="swatch" style={{ background: "var(--good)" }} />cheaper than usual</span><span><span className="swatch" style={{ background: "var(--danger)" }} />dearer than usual</span><span>outlined = this month</span></div>
          <p className="explain">{cal.advice} Prices also rise about {pct(cal.trend_pct_per_year, 0, false)} a year overall.</p>
        </>
      )}
    </Card>
  );
}

function Accuracy() {
  const { data, error, loading, reload } = useApi("/accuracy/");
  const [open, setOpen] = useState(null);
  if (loading && !data) return <Loading label="Comparing forecasts with what really happened…" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const tone = (v) => (v === null ? "neutral" : v >= 85 ? "good" : v >= 70 ? "info" : "warn");
  return (
    <div className="stack">
      <div className="kpis">
        <div className="kpi good"><div className="kpi-top"><span className="kpi-label">Overall accuracy</span></div>
          <div className="kpi-value">{data.overall_pct === null ? "—" : `${data.overall_pct}%`}</div><div className="kpi-hint">last 6 months, all items</div></div>
        <div className="kpi"><div className="kpi-top"><span className="kpi-label">Inside the predicted range</span></div>
          <div className="kpi-value">{data.within_range_pct === null ? "—" : `${data.within_range_pct}%`}</div><div className="kpi-hint">months where the real figure fell in the range</div></div>
        <div className="kpi"><div className="kpi-top"><span className="kpi-label">Most accurate</span></div>
          <div className="kpi-value small-value">{data.best.join(", ") || "—"}</div></div>
        <div className="kpi"><div className="kpi-top"><span className="kpi-label">Hardest to predict</span></div>
          <div className="kpi-value small-value">{data.worst.join(", ") || "—"}</div></div>
      </div>
      <Card title="Forecast vs reality by item" subtitle="Click an item to see each month">
        {data.items.length === 0 ? <Empty title="Not enough history yet" /> : (
          <table className="table">
            <thead><tr><th>Item</th><th className="num">Accuracy</th><th>Last months: predicted → actual</th></tr></thead>
            <tbody>{data.items.map((it) => [
              <tr key={it.item_id} className="clickable" onClick={() => setOpen(open === it.item_id ? null : it.item_id)}>
                <td><strong>{it.item}</strong></td>
                <td className="num"><Badge tone={tone(it.accuracy_pct)}>{it.accuracy_pct}%</Badge></td>
                <td className="small muted">{it.points.slice(-3).map((p) => `${monthName(p.month)}: ${fmt(p.predicted)} → ${fmt(p.actual)}`).join(" · ")}</td>
              </tr>,
              open === it.item_id && (
                <tr key={`${it.item_id}-d`} className="detail-row"><td colSpan="3">
                  <table className="table compact">
                    <thead><tr><th>Month</th><th className="num">Predicted</th><th className="num">Range</th><th className="num">Actual</th><th className="num">Off by</th><th>Source</th></tr></thead>
                    <tbody>{it.points.map((p) => (
                      <tr key={p.month}><td>{monthName(p.month)}</td><td className="num">{fmt(p.predicted)} {it.unit}</td>
                        <td className="num muted">{fmt(p.low)} – {fmt(p.high)}</td><td className="num"><strong>{fmt(p.actual)}</strong></td>
                        <td className="num">{p.actual ? pct(((p.predicted - p.actual) / p.actual) * 100, 0) : "—"}</td>
                        <td className="small muted">{p.source === "saved" ? "saved forecast" : "backtest"}</td></tr>
                    ))}</tbody>
                  </table>
                </td></tr>
              ),
            ])}</tbody>
          </table>
        )}
        <p className="muted small">{data.note}</p>
      </Card>
    </div>
  );
}
