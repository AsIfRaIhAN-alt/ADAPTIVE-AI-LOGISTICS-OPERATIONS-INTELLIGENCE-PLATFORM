import { BarChart, Donut, Meter } from "../components/Charts.jsx";
import Icon from "../components/icons.jsx";
import { KpiPop, PopFoot, PopHead } from "../components/KpiPop.jsx";
import { Badge, Card, Empty, ErrorBox, Kpi, Loading, PageHeader, RiskBadge, SeverityDot, useApi } from "../components/ui.jsx";
import { compact, fmt, money, monthName, pct, shortDate } from "../format.js";

export default function Dashboard({ user, go }) {
  const { data, error, loading, reload } = useApi("/dashboard/");
  if (loading && !data) return <Loading label="Analysing your data (the first run trains the models, about 30 seconds)…" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const k = data.kpis;
  const d = data.details;
  const cur = data.currency;
  const revChange = k.revenue_last_month ? ((k.revenue_this_month / k.revenue_last_month) - 1) * 100 : null;
  const can = (p) => user.permissions.includes(p);

  return (
    <>
      <PageHeader title={`Good ${greeting()}, ${user.display_name}`}
        subtitle={`${user.organization.name} · ${shortDate(data.today)}`}>
        <button className="btn ghost" onClick={reload}><Icon name="refresh" size={16} /> Refresh</button>
      </PageHeader>

      <div className="kpis">
        <KpiPop index={0} detail={<StockValueDetail rows={d.stock_value} cur={cur} total={k.stock_value} go={go} />}>
          <Kpi label="Stock value" value={compact(k.stock_value, cur)} hint={`${k.items} active items`} icon="box" />
        </KpiPop>
        <KpiPop index={1} detail={<UnderDetail rows={d.understock} go={go} />}>
          <Kpi label="Understock risk" value={k.understock} tone={k.understock ? "danger" : "good"} hint="items may run out" icon="alert" />
        </KpiPop>
        <KpiPop index={2} detail={<OverDetail rows={d.overstock} go={go} />}>
          <Kpi label="Overstock / expiry" value={k.overstock} tone={k.overstock ? "warn" : "good"} hint="items tie up cash" icon="box" />
        </KpiPop>
        <KpiPop index={3} detail={<PriceDetail rows={d.price_alerts} cur={cur} go={go} />}>
          <Kpi label="Price alerts" value={k.price_alerts} tone={k.price_alerts ? "info" : ""} hint="expected ±5% in 3 months" icon="trend" />
        </KpiPop>
        <KpiPop index={4} detail={<RevenueDetail rows={d.revenue} cur={cur} k={k} go={go} />}>
          <Kpi label="Revenue this month" value={compact(k.revenue_this_month, cur)}
            hint={revChange === null ? "month to date" : `month to date · last month ${compact(k.revenue_last_month, cur)}`} icon="cart" />
        </KpiPop>
        <KpiPop index={5} detail={<ReceivableDetail rows={d.receivables} cur={cur} go={go} />}>
          <Kpi label="Receivables" value={compact(k.receivables, cur)} hint={`${k.active_customers} active customers (90 days)`} icon="wallet" />
        </KpiPop>
      </div>

      <div className="grid-2-1">
        <Card title="Revenue, purchases and profit" subtitle="Last 12 months">
          <BarChart labels={data.finance_trend.map((m) => m.month)} xFormat={monthName}
            yFormat={(v) => compact(v)}
            series={[
              { name: "Revenue", values: data.finance_trend.map((m) => m.revenue), color: "var(--c1)" },
              { name: "Purchases", values: data.finance_trend.map((m) => m.purchases), color: "var(--c3)" },
              { name: "Net profit", values: data.finance_trend.map((m) => m.net_profit), color: "var(--c2)" },
            ]} />
        </Card>
        <Card title="Monthly budget" subtitle="Purchases recorded this month">
          {k.budget.monthly ? (
            <div className="budget-box">
              <div className="big-number">{pct(k.budget.utilization_pct, 0, false)}</div>
              <Meter value={k.budget.utilization_pct} />
              <dl className="dl">
                <dt>Spent</dt><dd>{money(k.budget.spent_this_month, cur)}</dd>
                <dt>Budget</dt><dd>{money(k.budget.monthly, cur)}</dd>
                <dt>Remaining</dt><dd>{money(k.budget.remaining, cur)}</dd>
                <dt>Recommended orders</dt><dd>{money(k.planned_spend, cur)}</dd>
              </dl>
            </div>
          ) : (
            <Empty title="No monthly budget set">An administrator can set one in Settings.</Empty>
          )}
        </Card>
      </div>

      <div className="grid-2">
        <Card title="Needs attention" actions={can("alerts") && <button className="btn ghost sm" onClick={() => go("alerts")}>All alerts</button>}>
          {data.alerts.length === 0 ? <Empty title="All clear">No open alerts.</Empty> : (
            <ul className="alert-list">
              {data.alerts.map((a) => (
                <li key={a.key} onClick={() => go(a.page, a.item_id ? { item: a.item_id } : undefined)}>
                  <SeverityDot severity={a.severity} />
                  <div>
                    <strong>{a.title}</strong>
                    <p className="muted small">{a.message}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Price watch" subtitle="AI price forecast for the next 3 months"
          actions={can("forecast") && <button className="btn ghost sm" onClick={() => go("forecast")}>Forecasts</button>}>
          {data.price_watch.length === 0 ? <Empty title="Prices look stable" /> : (
            <table className="table compact">
              <tbody>
                {data.price_watch.map((p) => (
                  <tr key={p.item_id} className="clickable" onClick={() => go("forecast", { item: p.item_id })}>
                    <td>{p.item}</td>
                    <td className="num">{money(p.current, cur, 2)}</td>
                    <td className="num">
                      <Badge tone={p.direction === "increase" ? "danger" : "good"}>
                        <Icon name={p.direction === "increase" ? "up" : "down"} size={12} /> {pct(p.pct)}
                      </Badge>
                    </td>
                    <td className="muted small">in {p.in_months} mo</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      <div className="grid-2">
        <Card title="Top items by expected spend" subtitle="Forecast for next month vs stock on hand">
          <table className="table compact">
            <thead><tr><th>Item</th><th className="num">Stock</th><th className="num">Forecast</th><th className="num">Cover</th><th>Status</th></tr></thead>
            <tbody>
              {data.top_items.map((t) => (
                <tr key={t.item_id} className="clickable" onClick={() => go("recommendations", { item: t.item_id })}>
                  <td>{t.item}</td>
                  <td className="num">{fmt(t.stock)}</td>
                  <td className="num">{fmt(t.forecast)} {t.unit}</td>
                  <td className="num">{t.cover_days === null ? "—" : `${fmt(t.cover_days)} d`}</td>
                  <td><RiskBadge level={t.risk} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title="Customer segments" subtitle="RFM analysis"
          actions={can("rfm") && <button className="btn ghost sm" onClick={() => go("rfm")}>Open RFM</button>}>
          {data.segments.length ? (
            <Donut items={data.segments.map((s) => ({ label: s.segment, value: s.customers, color: s.color }))}
              centerValue={data.segments.reduce((a, s) => a + s.customers, 0)} centerLabel="customers" />
          ) : <Empty title="No customer sales yet" />}
        </Card>
      </div>

      {can("sales_view") && (
        <Card title="Recent sales" actions={<button className="btn ghost sm" onClick={() => go("sales")}>All sales</button>}>
          <table className="table compact">
            <thead><tr><th>Invoice</th><th>Date</th><th>Customer</th><th className="num">Total</th><th>Status</th></tr></thead>
            <tbody>
              {data.recent_invoices.map((i) => (
                <tr key={i.id}>
                  <td>{i.number}</td><td>{shortDate(i.date)}</td><td>{i.customer || "Walk-in"}</td>
                  <td className="num">{money(i.total, cur)}</td>
                  <td><Badge tone={i.status === "paid" ? "good" : "warn"}>{i.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "morning" : h < 17 ? "afternoon" : "evening";
}

function StockValueDetail({ rows, cur, total, go }) {
  return (
    <>
      <PopHead title="Where your stock value is" sub="Items holding the most money, at the latest supplier price" />
      <table className="table compact">
        <thead><tr><th>Item</th><th className="num">Stock</th><th className="num">Value</th><th className="num">Share</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.item_id}><td>{r.item}</td><td className="num">{fmt(r.stock)} {r.unit}</td>
            <td className="num">{compact(r.value, cur)}</td><td className="num">{total ? `${((r.value / total) * 100).toFixed(0)}%` : "—"}</td></tr>
        ))}</tbody>
      </table>
      <PopFoot label="Open inventory" onClick={() => go("inventory")} />
    </>
  );
}

function UnderDetail({ rows, go }) {
  return (
    <>
      <PopHead title="Items that may run out" sub="Sorted by how soon stock runs out" />
      {rows.length === 0 ? <p className="muted">No item is at risk of running out.</p> : (
        <ul className="pop-list">{rows.map((r) => (
          <li key={r.item_id} onClick={() => go("recommendations", { item: r.item_id })}>
            <div className="row-between"><strong>{r.item}</strong><Badge tone={r.severity === "high" ? "danger" : "warn"}>{r.cover_days === null ? "—" : `${fmt(r.cover_days)} days left`}</Badge></div>
            <span className="muted small">Stock {fmt(r.stock)} {r.unit} · needs {fmt(r.forecast)} next month</span>
            {r.order_qty > 0 && <span className="small">Order <b>{fmt(r.order_qty)} {r.unit}</b> {r.urgency === "now" ? "today" : `by ${shortDate(r.order_by)}`}</span>}
          </li>
        ))}</ul>
      )}
      <PopFoot label="Open purchase plan" onClick={() => go("recommendations")} />
    </>
  );
}

function OverDetail({ rows, go }) {
  return (
    <>
      <PopHead title="Too much stock" sub="Cash tied up in stock, or goods that may expire" />
      {rows.length === 0 ? <p className="muted">No overstock or expiry risk.</p> : (
        <ul className="pop-list">{rows.map((r) => (
          <li key={r.item_id} onClick={() => go("recommendations", { item: r.item_id })}>
            <div className="row-between"><strong>{r.item}</strong><RiskBadge level={r.level} /></div>
            <span className="muted small">{r.text}</span>
            {r.excess ? <span className="small">About <b>{fmt(r.excess)} {r.unit}</b> more than 3 months of demand</span> : null}
          </li>
        ))}</ul>
      )}
      <PopFoot label="Open purchase plan" onClick={() => go("recommendations", undefined)} />
    </>
  );
}

function PriceDetail({ rows, cur, go }) {
  return (
    <>
      <PopHead title="Expected price changes" sub="AI forecast for the next 3 months" />
      {rows.length === 0 ? <p className="muted">No big price changes expected.</p> : (
        <table className="table compact">
          <thead><tr><th>Item</th><th className="num">Now</th><th className="num">Expected</th><th className="num">Change</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.item_id} className="clickable" onClick={() => go("forecast", { item: r.item_id })}>
              <td>{r.item}<div className="muted small">in {r.in_months} month{r.in_months > 1 ? "s" : ""} · {r.direction === "increase" ? "buy earlier" : "buy later"}</div></td>
              <td className="num">{money(r.current, cur)}</td><td className="num">{money(r.expected, cur)}</td>
              <td className="num"><Badge tone={r.direction === "increase" ? "danger" : "good"}>{pct(r.pct)}</Badge></td>
            </tr>
          ))}</tbody>
        </table>
      )}
      <PopFoot label="Open forecasts" onClick={() => go("forecast")} />
    </>
  );
}

function RevenueDetail({ rows, cur, k, go }) {
  return (
    <>
      <PopHead title="Revenue this month" sub={`Last month: ${money(k.revenue_last_month, cur)}`} />
      {rows.length === 0 ? <p className="muted">No sales yet this month.</p> : (
        <table className="table compact">
          <thead><tr><th>Best-selling items</th><th className="num">Qty</th><th className="num">Revenue</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.item}><td>{r.item}</td><td className="num">{fmt(r.quantity)}</td><td className="num">{money(r.value, cur)}</td></tr>)}</tbody>
        </table>
      )}
      <PopFoot label="Open sales" onClick={() => go("sales")} />
    </>
  );
}

function ReceivableDetail({ rows, cur, go }) {
  return (
    <>
      <PopHead title="Who owes you money" sub="Unpaid and partly paid invoices" />
      {rows.length === 0 ? <p className="muted">Everything is paid.</p> : (
        <table className="table compact">
          <thead><tr><th>Customer</th><th className="num">Invoices</th><th className="num">Due</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.name}><td>{r.name}</td><td className="num">{r.invoices ?? "—"}</td><td className="num">{money(r.due, cur)}</td></tr>)}</tbody>
        </table>
      )}
      <PopFoot label="Open customers" onClick={() => go("customers")} />
    </>
  );
}
