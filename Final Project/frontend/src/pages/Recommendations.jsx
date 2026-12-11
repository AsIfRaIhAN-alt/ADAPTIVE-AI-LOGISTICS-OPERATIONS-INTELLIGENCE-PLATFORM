import { useEffect, useState } from "react";
import { api, download } from "../api.js";
import { Meter } from "../components/Charts.jsx";
import Icon from "../components/icons.jsx";
import { KpiPop, PopHead } from "../components/KpiPop.jsx";
import { CreateOrdersModal } from "./PurchaseOrders.jsx";
import { Badge, Card, Confidence, Empty, ErrorBox, Field, Kpi, Loading, Modal, PageHeader, RiskBadge, Tabs, useApi } from "../components/ui.jsx";
import { compact, fmt, money, pct, shortDate } from "../format.js";

const FILTERS = [
  { key: "all", label: "All items" },
  { key: "order", label: "To order", test: (p) => p.quantity > 0 },
  { key: "under", label: "Understock", test: (p) => p.risk.level === "understock" },
  { key: "over", label: "Overstock / expiry", test: (p) => ["overstock", "expiry"].includes(p.risk.level) },
  { key: "price", label: "Price signal", test: (p) => p.price_signal?.alert },
];

export default function Recommendations({ user, notify, params, go }) {
  const { data, error, loading, reload } = useApi("/recommendations/");
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState(params.item ? String(params.item) : null);
  const [deciding, setDeciding] = useState(null);
  const [tab, setTab] = useState("plan");
  const [ordering, setOrdering] = useState(false);
  const canDecide = user.permissions.includes("decide");
  const cur = user.organization.currency;
  useEffect(() => {
    if (params.item) setOpen(String(params.item));
  }, [params.item]);

  if (loading && !data) return <Loading label="Building the purchase plan…" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const f = FILTERS.find((x) => x.key === filter);
  const rows = data.items.filter((p) => !f.test || f.test(p));
  const b = data.budget;
  const toOrder = data.items.filter((p) => p.quantity > 0);
  const savings = data.items.reduce((a, p) => a + (p.estimated_savings || 0), 0);
  const pick = (p) => { setTab("plan"); setFilter("all"); setOpen(String(p.item_id)); };

  return (
    <>
      <PageHeader title="Purchase plan" subtitle="What to buy, how much, when and from whom — combining demand forecast, stock, price forecast, delivery time, shelf life, budget and your team's learned buying habit.">
        {user.permissions.includes("import_export") && (
          <button className="btn ghost" onClick={() => download("/export/recommendations/", "purchase_plan.csv")}><Icon name="download" size={16} /> Export CSV</button>
        )}
        <button className="btn ghost" onClick={reload}><Icon name="refresh" size={16} /> Recalculate</button>
        {canDecide && toOrder.length > 0 && (
          <button className="btn primary" onClick={() => setOrdering(true)}><Icon name="clipboard" size={16} /> Create purchase orders</button>
        )}
      </PageHeader>
      <div className="kpis">
        <KpiPop index={0} detail={<OrderDetail rows={toOrder} cur={cur} onPick={pick} />}>
          <Kpi label="Items to order" value={toOrder.length} hint={`${toOrder.filter((p) => p.urgency === "now").length} need ordering today`} icon="cart" />
        </KpiPop>
        <KpiPop index={1} detail={<SpendDetail rows={toOrder} total={b.total_cost} cur={cur} onPick={pick} />}>
          <Kpi label="Planned spend" value={compact(b.total_cost, cur)} hint="at the recommended suppliers' prices" icon="wallet" />
        </KpiPop>
        <KpiPop index={2} detail={<SavingsDetail items={data.items} cur={cur} onPick={pick} />}>
          <Kpi label="Savings from buying early" value={compact(savings, cur)} hint="before expected price rises" icon="trend" tone="good" />
        </KpiPop>
        <KpiPop index={3} detail={<BudgetDetail b={b} items={toOrder} cur={cur} onPick={pick} />}>
          <div className="kpi">
            <div className="kpi-top"><span className="kpi-label">Budget left this month</span><Icon name="wallet" size={16} /></div>
            <div className="kpi-value">{b.budget_remaining === null ? "Not set" : compact(b.budget_remaining, cur)}</div>
            {b.utilization_pct !== null && b.utilization_pct !== undefined && <Meter value={b.utilization_pct} />}
            {b.over_budget && <div className="kpi-hint text-danger">The full plan exceeds the budget; urgent items are ranked first.</div>}
          </div>
        </KpiPop>
      </div>
      <Tabs tabs={[{ key: "plan", label: "Plan" }, { key: "whatif", label: "What-if planner" }, { key: "memory", label: "Organizational Memory" }, { key: "history", label: "Decision history" }]} value={tab} onChange={setTab} />
      {tab === "plan" && (
        <Card pad={false} actions={<Tabs tabs={FILTERS.map((x) => ({ ...x, count: x.test ? data.items.filter(x.test).length : data.items.length }))} value={filter} onChange={setFilter} />}>
          {rows.length === 0 ? <Empty title="Nothing in this view" /> : (
            <div className="table-wrap">
              <table className="table plan">
                <thead><tr><th>Item</th><th>Status</th><th className="num">Stock</th><th className="num">Next month</th><th className="num">Cover</th><th className="num">Order qty</th><th>When</th><th>Supplier</th><th className="num">Cost</th><th /></tr></thead>
                <tbody>
                  {rows.map((p) => {
                    const isOpen = open === String(p.item_id);
                    return [
                      <tr key={p.item_id} className={`clickable ${isOpen ? "open" : ""}`} onClick={() => setOpen(isOpen ? null : String(p.item_id))}>
                        <td><strong>{p.item}</strong>{p.personalization.applied && <Badge tone="info" title="Adjusted by Organizational Memory">learned</Badge>}
                          {p.price_signal?.alert && <Badge tone={p.price_signal.direction === "increase" ? "danger" : "good"}>{p.price_signal.direction === "increase" ? "price ↑" : "price ↓"} {pct(p.price_signal.pct, 0)}</Badge>}</td>
                        <td><RiskBadge level={p.risk.level} severity={p.risk.severity} /></td>
                        <td className="num">{fmt(p.stock)}{p.on_order > 0 && <div className="small text-info">+{fmt(p.on_order)} on order</div>}</td>
                        <td className="num">{fmt(p.forecast_next_month)}</td>
                        <td className="num">{p.cover_days === null ? "—" : `${fmt(p.cover_days)} d`}</td>
                        <td className="num"><strong>{p.quantity ? `${fmt(p.quantity)} ${p.unit}` : "—"}</strong></td>
                        <td>{p.urgency === "none" ? <span className="muted">—</span> : p.urgency === "now" ? <Badge tone="danger">today</Badge> : shortDate(p.order_by)}</td>
                        <td>{p.supplier?.name || "—"}</td>
                        <td className="num">{p.estimated_cost ? money(p.estimated_cost, cur) : "—"}{p.within_budget === false && <div className="text-danger small">over budget</div>}</td>
                        <td className="num"><Icon name={isOpen ? "up" : "down"} size={14} /></td>
                      </tr>,
                      isOpen && (
                        <tr key={`${p.item_id}-d`} className="detail-row">
                          <td colSpan="10">
                            <div className="detail">
                              <div>
                                <h3>Why this recommendation</h3>
                                <ol className="reasons">{p.reasons.map((r, i) => <li key={i}>{r}</li>)}</ol>
                                <div className="chips">
                                  <Confidence level={p.confidence} />
                                  <span className="muted small">Safety stock {fmt(p.safety_stock)} · reorder point {fmt(p.reorder_point)} · {p.risk.text}</span>
                                </div>
                              </div>
                              <div>
                                <h3>Supplier options</h3>
                                {p.suppliers.length === 0 ? <p className="muted">No supplier prices recorded.</p> : (
                                  <table className="table compact">
                                    <thead><tr><th>Supplier</th><th className="num">Price</th><th className="num">Delivery</th><th>Quality</th></tr></thead>
                                    <tbody>{p.suppliers.map((s, i) => (
                                      <tr key={s.id}><td>{i === 0 && <Badge tone="good">chosen</Badge>} {s.name}</td><td className="num">{money(s.price, cur, 2)}</td><td className="num">{s.delivery_days} d</td><td>{"★".repeat(s.quality)}</td></tr>
                                    ))}</tbody>
                                  </table>
                                )}
                                <div className="form-actions">
                                  {user.permissions.includes("forecast") && <button className="btn ghost sm" onClick={() => go("forecast", { item: p.item_id })}>Forecast</button>}
                                  {canDecide && <button className="btn primary sm" onClick={() => setDeciding(p)}>Decide…</button>}
                                </div>
                              </div>
                            </div>
                          </td>
                        </tr>
                      ),
                    ];
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
      {tab === "whatif" && <WhatIf cur={cur} budget={b} />}
      {tab === "memory" && <Memory canDecide={canDecide} notify={notify} />}
      {ordering && <CreateOrdersModal items={data.items} cur={cur} onClose={() => setOrdering(false)}
        onDone={(orders) => { setOrdering(false); notify(`${orders.length} purchase order(s) created as drafts.`); go("orders"); }} />}
      {tab === "history" && <History />}
      {deciding && <DecideModal plan={deciding} user={user} cur={cur} onClose={() => setDeciding(null)}
        onDone={(res) => {
          setDeciding(null);
          notify(res.memory ? `Decision saved. Learned habit for this item: ${(res.memory.factor * 100).toFixed(0)}% of suggestions (${res.memory.decisions} decisions).` : "Decision saved.");
          reload();
        }} />}
    </>
  );
}

function DecideModal({ plan, user, cur, onClose, onDone }) {
  const [action, setAction] = useState("accept");
  const [qty, setQty] = useState(plan.quantity);
  const [reason, setReason] = useState("");
  const [learn, setLearn] = useState(true);
  const [record, setRecord] = useState(false);
  const [err, setErr] = useState(null);
  const canRecord = user.permissions.includes("inventory_edit");
  const submit = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      onDone(await api("/decisions/", { method: "POST", body: { item: plan.item_id, action, final_qty: action === "modify" ? Number(qty) : undefined, reason, learn, record_purchase: record } }));
    } catch (ex) {
      setErr(ex);
    }
  };
  const fe = err?.fields || {};
  const final = action === "accept" ? plan.quantity : action === "reject" ? 0 : Number(qty || 0);
  return (
    <Modal title={`Decide: ${plan.item}`} onClose={onClose}>
      <form onSubmit={submit} className="stack">
        <p>Recommended: <strong>{fmt(plan.quantity)} {plan.unit}</strong>{plan.supplier && <> from <strong>{plan.supplier.name}</strong></>}{plan.estimated_cost ? <> for about {money(plan.estimated_cost, cur)}</> : null}.</p>
        <div className="segmented">
          {[["accept", "Accept"], ["modify", "Change quantity"], ["reject", "Reject"]].map(([k, l]) => (
            <button type="button" key={k} className={action === k ? "active" : ""} onClick={() => setAction(k)}>{l}</button>
          ))}
        </div>
        {action === "modify" && <Field label="Quantity you will order" error={fe.final_qty}><input type="number" min="0" value={qty} onChange={(e) => setQty(e.target.value)} /></Field>}
        {action !== "accept" && <Field label="Reason (required)" error={fe.reason}><input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. limited budget this month" /></Field>}
        {action !== "reject" && (
          <label className="check"><input type="checkbox" checked={learn} onChange={(e) => setLearn(e.target.checked)} />
            Learn from this decision (Organizational Memory). Untick for a one-off situation.</label>
        )}
        {canRecord && final > 0 && (
          <label className="check"><input type="checkbox" checked={record} onChange={(e) => setRecord(e.target.checked)} />
            Also record a purchase of {fmt(final)} {plan.unit} today at {money(plan.unit_price, cur, 2)}</label>
        )}
        <p className="muted small">The system never places orders itself; this records your decision.</p>
        {err && !Object.keys(fe).length && <ErrorBox error={err} />}
        <div className="form-actions">
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button>
          <button className="btn primary">Save decision</button>
        </div>
      </form>
    </Modal>
  );
}

function Memory({ canDecide, notify }) {
  const mem = useApi("/memory/");
  const reset = async (m) => {
    if (!window.confirm(`Forget the learned habit for ${m.item}?`)) return;
    await api(`/memory/?item=${m.item_id}`, { method: "DELETE" });
    notify("Learned habit reset.");
    mem.reload();
  };
  return (
    <Card title="What the system has learned" subtitle="Ratio of your final order to the recommendation, blended over confirmed decisions. Applied after 5 decisions.">
      {mem.loading && <Loading />}
      {mem.data && (mem.data.length === 0 ? <Empty title="Nothing learned yet">Accept or change recommendations to teach the system your habits.</Empty> : (
        <table className="table">
          <thead><tr><th>Item</th><th className="num">Learned factor</th><th>Meaning</th><th className="num">Decisions</th><th>Status</th><th /></tr></thead>
          <tbody>
            {mem.data.map((m) => (
              <tr key={m.item_id}>
                <td>{m.item}</td><td className="num">{m.factor.toFixed(2)}</td>
                <td className="muted">{Math.abs(m.factor - 1) < 0.02 ? "orders as recommended" : `orders ${Math.round(Math.abs(m.factor - 1) * 100)}% ${m.factor < 1 ? "less" : "more"} than recommended`}</td>
                <td className="num">{m.decisions}</td>
                <td>{m.applied ? <Badge tone="good">applied</Badge> : <Badge>learning {m.decisions}/5</Badge>}</td>
                <td className="num">{canDecide && <button className="btn ghost sm" onClick={() => reset(m)}>Reset</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </Card>
  );
}

function History() {
  const h = useApi("/decisions/");
  return (
    <Card title="Decision history">
      {h.loading && <Loading />}
      <ErrorBox error={h.error} />
      {h.data && (h.data.length === 0 ? <Empty title="No decisions yet" /> : (
        <table className="table">
          <thead><tr><th>Date</th><th>Item</th><th>Decision</th><th className="num">Recommended</th><th className="num">Final</th><th>Reason</th><th>By</th></tr></thead>
          <tbody>
            {h.data.map((d) => (
              <tr key={d.id}>
                <td>{shortDate(d.decided_at)}</td><td>{d.item}</td>
                <td><Badge tone={d.action === "accept" ? "good" : d.action === "modify" ? "info" : "danger"}>{d.action}</Badge>{d.learned && <Badge>learned</Badge>}</td>
                <td className="num">{fmt(d.recommended_qty)}</td><td className="num">{fmt(d.final_qty)}</td>
                <td className="muted small">{d.reason || "—"}</td><td>{d.decided_by || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </Card>
  );
}

function OrderDetail({ rows, cur, onPick }) {
  return (
    <>
      <PopHead title="What to order" sub="Most urgent first · click an item to see why" />
      {rows.length === 0 ? <p className="muted">Nothing needs ordering right now.</p> : (
        <table className="table compact">
          <thead><tr><th>Item</th><th className="num">Qty</th><th>When</th><th className="num">Cost</th></tr></thead>
          <tbody>{rows.slice(0, 12).map((p) => (
            <tr key={p.item_id} className="clickable" onClick={() => onPick(p)}>
              <td>{p.item}<div className="muted small">{p.supplier?.name || "no supplier price"}</div></td>
              <td className="num">{fmt(p.quantity)} {p.unit}</td>
              <td>{p.urgency === "now" ? <Badge tone="danger">today</Badge> : shortDate(p.order_by)}</td>
              <td className="num">{p.estimated_cost ? money(p.estimated_cost, cur) : "—"}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {rows.length > 12 && <p className="muted small">and {rows.length - 12} more in the table below</p>}
    </>
  );
}

function SpendDetail({ rows, total, cur, onPick }) {
  const byCost = rows.filter((p) => p.estimated_cost).sort((a, b) => b.estimated_cost - a.estimated_cost);
  const bySupplier = {};
  byCost.forEach((p) => { const n = p.supplier?.name || "Unknown"; bySupplier[n] = (bySupplier[n] || 0) + p.estimated_cost; });
  const suppliers = Object.entries(bySupplier).sort((a, b) => b[1] - a[1]);
  return (
    <>
      <PopHead title="Where the money goes" sub={`Total ${money(total, cur)} if every recommendation is ordered`} />
      <table className="table compact">
        <thead><tr><th>Item</th><th className="num">Cost</th><th className="num">Share</th></tr></thead>
        <tbody>{byCost.slice(0, 6).map((p) => (
          <tr key={p.item_id} className="clickable" onClick={() => onPick(p)}><td>{p.item}</td><td className="num">{money(p.estimated_cost, cur)}</td>
            <td className="num">{total ? `${((p.estimated_cost / total) * 100).toFixed(0)}%` : "—"}</td></tr>
        ))}</tbody>
      </table>
      {suppliers.length > 0 && (
        <table className="table compact">
          <thead><tr><th>By supplier</th><th className="num">Cost</th></tr></thead>
          <tbody>{suppliers.map(([n, v]) => <tr key={n}><td>{n}</td><td className="num">{money(v, cur)}</td></tr>)}</tbody>
        </table>
      )}
    </>
  );
}

function SavingsDetail({ items, cur, onPick }) {
  const rows = items.filter((p) => p.estimated_savings > 0).sort((a, b) => b.estimated_savings - a.estimated_savings);
  const falling = items.filter((p) => p.price_signal?.alert && p.price_signal.direction === "decrease");
  return (
    <>
      <PopHead title="Buying before prices rise" sub="One extra month is bought now for items whose price is expected to rise 5% or more" />
      {rows.length === 0 ? <p className="muted">No price rises expected, so there is nothing to buy early.</p> : (
        <table className="table compact">
          <thead><tr><th>Item</th><th className="num">Price rise</th><th className="num">Saving</th></tr></thead>
          <tbody>{rows.map((p) => (
            <tr key={p.item_id} className="clickable" onClick={() => onPick(p)}>
              <td>{p.item}<div className="muted small">in {p.price_signal.in_months} month{p.price_signal.in_months > 1 ? "s" : ""}</div></td>
              <td className="num"><Badge tone="danger">{pct(p.price_signal.pct)}</Badge></td>
              <td className="num">{money(p.estimated_savings, cur)}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
      {falling.length > 0 && (
        <p className="small" style={{ marginTop: 10 }}>
          <b>Prices expected to fall:</b> {falling.map((p) => `${p.item} (${pct(p.price_signal.pct, 0)})`).join(", ")}. Only the minimum is recommended for these now.
        </p>
      )}
    </>
  );
}

function BudgetDetail({ b, items, cur, onPick }) {
  const over = items.filter((p) => p.within_budget === false);
  if (b.budget_remaining === null) {
    return (<><PopHead title="Monthly budget" /><p className="muted">No monthly budget is set. An administrator can set one in Settings.</p></>);
  }
  return (
    <>
      <PopHead title="Monthly budget" sub={`${pct(b.utilization_pct, 0, false)} already used this month`} />
      <dl className="dl">
        <dt>Budget</dt><dd>{money(b.monthly, cur)}</dd>
        <dt>Spent so far</dt><dd>{money(b.spent_this_month, cur)}</dd>
        <dt>Remaining</dt><dd>{money(b.budget_remaining, cur)}</dd>
        <dt>Recommended orders</dt><dd>{money(b.total_cost, cur)}</dd>
        <dt>After ordering everything</dt><dd className={b.budget_remaining - b.total_cost < 0 ? "text-danger" : "text-good"}>{money(b.budget_remaining - b.total_cost, cur)}</dd>
      </dl>
      {over.length > 0 && (
        <>
          <h3>Do not fit in the budget</h3>
          <ul className="pop-list">{over.map((p) => (
            <li key={p.item_id} onClick={() => onPick(p)}><div className="row-between"><strong>{p.item}</strong><span>{money(p.estimated_cost, cur)}</span></div>
              <span className="muted small">Consider a smaller order or postponing.</span></li>
          ))}</ul>
        </>
      )}
    </>
  );
}

const RISK_TEXT = { understock: "Understock", overstock: "Overstock", expiry: "Expiry risk", ok: "Healthy", no_data: "No data" };

function WhatIf({ cur, budget }) {
  const [sc, setSc] = useState({ demand_pct: 0, price_pct: 0, extra_delivery_days: 0, budget: budget.monthly || "", category_demand_pct: {} });
  const [cat, setCat] = useState({ name: "", pct: 20 });
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async (next = sc) => {
    setBusy(true);
    setErr(null);
    try {
      setRes(await api("/whatif/", { method: "POST", body: next }));
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => { run(); /* first run with the current settings */ }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k) => (e) => setSc({ ...sc, [k]: e.target.value });
  const presets = [
    { label: "Eid rush (+30% demand)", v: { demand_pct: 30 } },
    { label: "Slow month (−20%)", v: { demand_pct: -20 } },
    { label: "Prices up 10%", v: { price_pct: 10 } },
    { label: "Late deliveries (+5 days)", v: { extra_delivery_days: 5 } },
    { label: "Budget cut 25%", v: { budget: budget.monthly ? Math.round(budget.monthly * 0.75) : "" } },
  ];
  const applyPreset = (v) => { const next = { ...sc, ...v }; setSc(next); run(next); };
  const addCat = () => {
    if (!cat.name) return;
    const next = { ...sc, category_demand_pct: { ...sc.category_demand_pct, [cat.name]: Number(cat.pct) } };
    setSc(next);
    run(next);
  };
  const removeCat = (name) => {
    const rest = { ...sc.category_demand_pct };
    delete rest[name];
    const next = { ...sc, category_demand_pct: rest };
    setSc(next);
    run(next);
  };
  const reset = () => { const next = { demand_pct: 0, price_pct: 0, extra_delivery_days: 0, budget: budget.monthly || "", category_demand_pct: {} }; setSc(next); run(next); };
  const row = (label, key, fmtv = (v) => fmt(v)) => {
    const a = res.before[key];
    const b = res.after[key];
    const diff = typeof a === "number" && typeof b === "number" ? b - a : null;
    return (
      <tr key={key}><td>{label}</td><td className="num">{a === null ? "—" : fmtv(a)}</td><td className="num"><strong>{b === null ? "—" : fmtv(b)}</strong></td>
        <td className={`num ${diff > 0 ? "text-danger" : diff < 0 ? "text-good" : "muted"}`}>{diff ? `${diff > 0 ? "+" : ""}${fmtv(diff)}` : "—"}</td></tr>
    );
  };
  return (
    <div className="grid-1-2">
      <Card title="Scenario" subtitle="Test a decision before you make it. Nothing is saved.">
        <div className="chips">{presets.map((p) => <button key={p.label} className="btn ghost sm" onClick={() => applyPreset(p.v)}>{p.label}</button>)}</div>
        <div className="stack">
          <Field label={`Demand change: ${sc.demand_pct > 0 ? "+" : ""}${sc.demand_pct}%`}>
            <input type="range" min="-50" max="100" step="5" value={sc.demand_pct} onChange={set("demand_pct")} onMouseUp={() => run()} onTouchEnd={() => run()} onKeyUp={() => run()} />
          </Field>
          <Field label={`Supplier price change: ${sc.price_pct > 0 ? "+" : ""}${sc.price_pct}%`}>
            <input type="range" min="-30" max="50" step="1" value={sc.price_pct} onChange={set("price_pct")} onMouseUp={() => run()} onTouchEnd={() => run()} onKeyUp={() => run()} />
          </Field>
          <Field label={`Extra delivery delay: ${sc.extra_delivery_days} days`}>
            <input type="range" min="0" max="21" step="1" value={sc.extra_delivery_days} onChange={set("extra_delivery_days")} onMouseUp={() => run()} onTouchEnd={() => run()} onKeyUp={() => run()} />
          </Field>
          <Field label="Monthly budget" hint="Leave empty for no budget">
            <input type="number" min="0" value={sc.budget} onChange={set("budget")} onBlur={() => run()} />
          </Field>
          <div>
            <span className="field-label">Change one category only</span>
            <div className="inline-form">
              <select value={cat.name} onChange={(e) => setCat({ ...cat, name: e.target.value })}>
                <option value="">Category…</option>
                {(res?.categories || []).map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
              <input type="number" value={cat.pct} onChange={(e) => setCat({ ...cat, pct: e.target.value })} style={{ maxWidth: 90 }} />
              <button className="btn ghost" onClick={addCat}>Add</button>
            </div>
            <div className="chips" style={{ marginTop: 8 }}>{Object.entries(sc.category_demand_pct).map(([k, v]) => (
              <Badge key={k} tone="info">{k} {v > 0 ? "+" : ""}{v}% <button className="chip-x" onClick={() => removeCat(k)} aria-label={`Remove ${k}`}>×</button></Badge>
            ))}</div>
          </div>
          <div className="form-actions"><button className="btn ghost" onClick={reset}>Reset</button><button className="btn primary" disabled={busy} onClick={() => run()}>{busy ? "Calculating…" : "Recalculate"}</button></div>
        </div>
      </Card>
      <div className="stack">
        <ErrorBox error={err} />
        {!res ? <Loading label="Calculating scenario…" /> : (
          <>
            <Card title="Today vs scenario">
              <table className="table compact">
                <thead><tr><th /><th className="num">Today</th><th className="num">Scenario</th><th className="num">Change</th></tr></thead>
                <tbody>
                  {row("Items to order", "items_to_order")}
                  {row("Order today", "order_now")}
                  {row("Cost of recommended orders", "total_cost", (v) => money(v, cur))}
                  {row("Items at risk of running out", "understock")}
                  {row("Items overstocked", "overstock")}
                  {row("Orders that do not fit the budget", "not_in_budget")}
                </tbody>
              </table>
              {res.after.over_budget && <p className="explain">In this scenario the recommended orders cost more than the remaining budget. The most urgent items are funded first.</p>}
            </Card>
            <Card title={`Items that change (${res.changes.length})`}>
              {res.changes.length === 0 ? <Empty title="No item changes">This scenario does not change any recommendation.</Empty> : (
                <div className="table-wrap">
                  <table className="table compact">
                    <thead><tr><th>Item</th><th className="num">Order today</th><th className="num">In scenario</th><th className="num">Cost change</th><th>Risk</th></tr></thead>
                    <tbody>{res.changes.map((c) => (
                      <tr key={c.item_id}>
                        <td>{c.item}</td>
                        <td className="num">{fmt(c.qty_before)} {c.unit}</td>
                        <td className="num"><strong>{fmt(c.qty_after)} {c.unit}</strong></td>
                        <td className="num">{money((c.cost_after || 0) - (c.cost_before || 0), cur)}</td>
                        <td className="small">{c.risk_before === c.risk_after ? RISK_TEXT[c.risk_after] : `${RISK_TEXT[c.risk_before]} → ${RISK_TEXT[c.risk_after]}`}{c.in_budget_after === false && <div className="text-danger">over budget</div>}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
