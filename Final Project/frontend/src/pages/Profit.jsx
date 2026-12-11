import { useState } from "react";
import { api } from "../api.js";
import { HBars } from "../components/Charts.jsx";
import { Badge, Card, Empty, ErrorBox, Kpi, Loading, PageHeader, Tabs, useApi } from "../components/ui.jsx";
import { compact, fmt, money, pct } from "../format.js";

const CLASS = {
  star: ["Star", "good"], volume: ["Volume", "info"], niche: ["Niche", "neutral"], slow: ["Slow", "warn"], loss: ["Loss", "danger"],
};

export default function Profit({ user, notify }) {
  const [tab, setTab] = useState("profit");
  return (
    <>
      <PageHeader title="Profit & pricing" subtitle="Which items really make money, and what to charge when supplier prices change." />
      <Tabs tabs={[{ key: "profit", label: "Profit per item" }, { key: "pricing", label: "Price advisor" }]} value={tab} onChange={setTab} />
      {tab === "profit" ? <ProfitView user={user} /> : <Pricing user={user} notify={notify} />}
    </>
  );
}

function ProfitView({ user }) {
  const [days, setDays] = useState(90);
  const { data, error, loading, reload } = useApi(`/profit/?days=${days}`, [days]);
  const [filter, setFilter] = useState("");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const cur = data.currency;
  const rows = data.items.filter((r) => !filter || r.class === filter);
  const counts = Object.fromEntries(Object.keys(CLASS).map((k) => [k, data.items.filter((r) => r.class === k).length]));
  return (
    <div className="stack">
      <div className="kpis">
        <Kpi label={`Revenue (${days} days)`} value={compact(data.revenue, cur)} icon="cart" />
        <Kpi label="Gross profit" value={compact(data.gross_profit, cur)} tone="good" icon="trend" />
        <Kpi label="Average margin" value={data.margin_pct === null ? "—" : `${data.margin_pct}%`} icon="tag" />
        <Kpi label="Items making 80% of profit" value={`${data.items_making_80pct} of ${data.items.length}`} hint="focus your attention here" icon="target" />
      </div>
      <div className="grid-2-1">
        <Card title="Profit by item" actions={<>
          <select value={days} onChange={(e) => setDays(Number(e.target.value))} style={{ width: "auto" }}>
            <option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value={180}>Last 180 days</option><option value={365}>Last 12 months</option>
          </select>
          <Tabs value={filter} onChange={setFilter} tabs={[{ key: "", label: "All" }, ...Object.entries(CLASS).filter(([k]) => counts[k]).map(([k, [l]]) => ({ key: k, label: l, count: counts[k] }))]} />
        </>}>
          {rows.length === 0 ? <Empty title="No sales in this period" /> : (
            <div className="table-wrap">
              <table className="table compact">
                <thead><tr><th>Item</th><th className="num">Sold</th><th className="num">Revenue</th><th className="num">Profit</th><th className="num">Margin</th><th className="num">Per unit</th><th className="num">Stock lasts</th><th>Type</th></tr></thead>
                <tbody>{rows.map((r) => (
                  <tr key={r.item_id} title={r.tip}>
                    <td><strong>{r.item}</strong><div className="muted small">{r.tip}</div></td>
                    <td className="num">{fmt(r.quantity)} {r.unit}</td>
                    <td className="num">{money(r.revenue, cur)}</td>
                    <td className={`num ${r.gross_profit < 0 ? "text-danger" : ""}`}><strong>{money(r.gross_profit, cur)}</strong></td>
                    <td className="num">{r.margin_pct}%</td>
                    <td className="num">{money(r.profit_per_unit, cur, 2)}</td>
                    <td className="num">{r.days_of_stock === null ? "—" : `${fmt(r.days_of_stock)} d`}</td>
                    <td><Badge tone={CLASS[r.class][1]}>{CLASS[r.class][0]}</Badge></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </Card>
        <div className="stack">
          <Card title="Top earners"><HBars rows={data.items.slice(0, 8).map((r) => ({ label: r.item, value: r.gross_profit, color: "var(--c2)" }))} format={(v) => compact(v, cur)} /></Card>
          <Card title="What the types mean">
            <ul className="plain-list small">
              <li><span><Badge tone="good">Star</Badge> high profit and healthy margin. Never let it run out.</span></li>
              <li><span><Badge tone="info">Volume</Badge> high profit from big sales at a thin margin.</span></li>
              <li><span><Badge>Niche</Badge> good margin, small sales. Promote it.</span></li>
              <li><span><Badge tone="warn">Slow</Badge> sells slowly and ties up cash.</span></li>
              <li><span><Badge tone="danger">Loss</Badge> sold below cost.</span></li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Pricing({ user, notify }) {
  const { data, error, loading, reload } = useApi("/pricing/");
  const [target, setTarget] = useState(null);
  const [busy, setBusy] = useState(null);
  const canEdit = user.permissions.includes("inventory_edit");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const cur = data.currency;
  const saveTarget = async () => {
    try {
      await api("/finance/settings/", { method: "PATCH", body: { target_margin_pct: target } });
      setTarget(null);
      notify("Target margin saved.");
      reload();
    } catch (e) {
      notify(e.message, "danger");
    }
  };
  const apply = async (r) => {
    if (!window.confirm(`Change the selling price of ${r.item} from ${money(r.sell_price, cur)} to ${money(r.suggested_price, cur)}?`)) return;
    setBusy(r.item_id);
    try {
      await api(`/items/${r.item_id}/`, { method: "PATCH", body: { sell_price: r.suggested_price } });
      notify(`${r.item} now sells at ${money(r.suggested_price, cur)}.`);
      reload();
    } catch (e) {
      notify(e.message, "danger");
    } finally {
      setBusy(null);
    }
  };
  const raise = data.items.filter((r) => r.status === "raise").length;
  return (
    <div className="stack">
      <Card title="Price advisor" subtitle="Compares your selling price with today's best supplier price and the AI price forecast"
        actions={target === null ? (
          <button className="btn ghost sm" onClick={() => setTarget(data.target_margin_pct)}>Target margin: {data.target_margin_pct}% · edit</button>
        ) : (
          <div className="inline-form" style={{ marginTop: 0 }}>
            <input type="number" min="0" max="90" value={target} onChange={(e) => setTarget(e.target.value)} style={{ width: 90 }} />
            <button className="btn primary sm" onClick={saveTarget}>Save</button><button className="btn ghost sm" onClick={() => setTarget(null)}>Cancel</button>
          </div>
        )}>
        {raise > 0 && <p className="explain">{raise} item(s) will fall below your target margin when the expected supplier price changes arrive.</p>}
        {data.items.length === 0 ? <Empty title="No items with a selling price" /> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Item</th><th className="num">Cost now</th><th className="num">Cost soon</th><th className="num">Selling price</th><th className="num">Margin now → soon</th><th className="num">Suggested</th><th>Advice</th><th /></tr></thead>
              <tbody>{data.items.map((r) => (
                <tr key={r.item_id}>
                  <td><strong>{r.item}</strong></td>
                  <td className="num">{money(r.cost_now, cur, 2)}</td>
                  <td className="num">{money(r.cost_future, cur, 2)}{r.cost_change_pct ? <div className={`small ${r.cost_change_pct > 0 ? "text-danger" : "text-good"}`}>{pct(r.cost_change_pct)}{r.in_months ? ` in ${r.in_months} mo` : ""}</div> : null}</td>
                  <td className="num">{money(r.sell_price, cur)}</td>
                  <td className="num">{r.margin_now_pct}% → <span className={r.margin_future_pct < data.target_margin_pct ? "text-danger" : ""}>{r.margin_future_pct}%</span></td>
                  <td className="num"><strong>{money(r.suggested_price, cur)}</strong></td>
                  <td className="small"><Badge tone={r.status === "raise" ? "danger" : r.status === "room" ? "info" : "good"}>{r.status === "raise" ? "raise price" : r.status === "room" ? "room to lower" : "fine"}</Badge><div className="muted">{r.advice}</div></td>
                  <td className="num">{canEdit && r.status !== "ok" && r.suggested_price !== r.sell_price && (
                    <button className="btn ghost sm" disabled={busy === r.item_id} onClick={() => apply(r)}>Apply</button>
                  )}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
