import { useState } from "react";
import { api } from "../api.js";
import { Badge, Card, Empty, ErrorBox, Loading, PageHeader, SeverityDot, Tabs, useApi } from "../components/ui.jsx";
import { fmt, money, shortDate } from "../format.js";

const GROUPS = [
  { key: "all", label: "All" },
  { key: "stock", label: "Stock", types: ["understock", "overstock", "expiry"] },
  { key: "price", label: "Price", types: ["price_increase", "price_decrease"] },
  { key: "budget", label: "Budget", types: ["budget"] },
  { key: "market", label: "Market", types: ["market"] },
  { key: "other", label: "Unusual & customers", types: ["anomaly", "customers"] },
];

const TYPE_LABEL = {
  understock: "Understock", overstock: "Overstock", expiry: "Expiry", price_increase: "Price up",
  price_decrease: "Price down", budget: "Budget", market: "Market watch", anomaly: "Unusual purchase", customers: "Customers",
};

export default function Alerts({ go, notify, user }) {
  const [showDismissed, setShowDismissed] = useState(false);
  const { data, error, loading, reload } = useApi(`/alerts/${showDismissed ? "?all=1" : ""}`, [showDismissed]);
  const anomalies = useApi("/anomalies/");
  const [group, setGroup] = useState("all");
  const cur = user.organization.currency;

  const toggle = async (a) => {
    try {
      await api("/alerts/", { method: "POST", body: { key: a.key, dismiss: !a.dismissed } });
      notify(a.dismissed ? "Alert restored." : "Alert dismissed for this month.");
      reload();
    } catch (e) {
      notify(e.message, "danger");
    }
  };

  const list = (data || []).filter((a) => group === "all" || GROUPS.find((g) => g.key === group).types.includes(a.type));
  const count = (g) => (data || []).filter((a) => g.key === "all" || g.types.includes(a.type)).length;

  return (
    <>
      <PageHeader title="Alerts" subtitle="Stock risk, expected price changes, budget use, unusual purchases and customer churn.">
        <label className="check">
          <input type="checkbox" checked={showDismissed} onChange={(e) => setShowDismissed(e.target.checked)} />
          Show dismissed
        </label>
      </PageHeader>
      <Tabs tabs={GROUPS.map((g) => ({ ...g, count: data ? count(g) : undefined }))} value={group} onChange={setGroup} />
      {loading && !data && <Loading />}
      <ErrorBox error={error} onRetry={reload} />
      {data && (list.length === 0 ? <Card><Empty title="No alerts here">Everything in this group looks fine.</Empty></Card> : (
        <div className="alert-cards">
          {list.map((a) => (
            <div key={a.key} className={`alert-card ${a.severity} ${a.dismissed ? "dismissed" : ""}`}>
              <SeverityDot severity={a.severity} />
              <div className="alert-main">
                <div className="alert-title">
                  <strong>{a.title}</strong>
                  <Badge>{TYPE_LABEL[a.type] || a.type}</Badge>
                  <Badge tone={a.severity === "high" ? "danger" : a.severity === "medium" ? "warn" : "neutral"}>{a.severity}</Badge>
                </div>
                <p>{a.message}</p>
              </div>
              <div className="alert-actions">
                {a.page !== "alerts" && (
                  <button className="btn ghost sm" onClick={() => go(a.page, a.item_id ? { item: a.item_id } : undefined)}>Open</button>
                )}
                <button className="btn ghost sm" onClick={() => toggle(a)}>{a.dismissed ? "Restore" : "Dismiss"}</button>
              </div>
            </div>
          ))}
        </div>
      ))}

      <Card title="Unusual purchases" subtitle="Isolation Forest on unit cost and quantity compared with each item's usual purchases (last 120 days)">
        {anomalies.loading && <Loading />}
        {anomalies.data && (anomalies.data.length === 0 ? <Empty title="No unusual purchases found" /> : (
          <table className="table">
            <thead><tr><th>Date</th><th>Item</th><th>Supplier</th><th className="num">Qty</th><th className="num">Unit cost</th><th>Why it was flagged</th></tr></thead>
            <tbody>
              {anomalies.data.map((f) => (
                <tr key={f.transaction_id}>
                  <td>{shortDate(f.date)}</td><td>{f.item}</td><td>{f.supplier || "—"}</td>
                  <td className="num">{fmt(f.quantity)}</td><td className="num">{money(f.unit_cost, cur, 2)}</td>
                  <td>{f.reasons.join(" ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ))}
      </Card>
    </>
  );
}
