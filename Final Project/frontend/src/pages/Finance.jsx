import { useState } from "react";
import { api } from "../api.js";
import { BarChart, HBars, LineChart, Meter } from "../components/Charts.jsx";
import { KpiPop, PopHead } from "../components/KpiPop.jsx";
import { Card, Empty, ErrorBox, Field, Kpi, Loading, PageHeader, useApi } from "../components/ui.jsx";
import { compact, money, monthName, pct, shortDate, today } from "../format.js";

const CATS = [["rent", "Rent"], ["salary", "Salaries"], ["utilities", "Utilities"], ["transport", "Transport"], ["maintenance", "Maintenance"], ["other", "Other"]];

export default function Finance({ user, notify }) {
  const { data, error, loading, reload } = useApi("/finance/");
  const expenses = useApi("/expenses/");
  const depts = useApi("/departments/");
  const [f, setF] = useState({ category: "utilities", amount: "", date: today(), department: "", note: "" });
  const [err, setErr] = useState(null);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const cur = data.currency;
  const m = data.this_month;
  const last = data.months[data.months.length - 2];

  const addExpense = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      await api("/expenses/", { method: "POST", body: { ...f, department: f.department || null } });
      setF({ ...f, amount: "", note: "" });
      notify("Expense recorded.");
      expenses.reload();
      reload();
    } catch (ex) {
      setErr(ex);
    }
  };

  return (
    <>
      <PageHeader title="Finance" subtitle="Revenue, cost of goods, expenses, profit and budget utilization. Cost of goods uses each item's average purchase cost." />
      <div className="kpis">
        <KpiPop index={0} detail={<TrendDetail title="Revenue by month" sub="Sales invoices, last 6 months" months={data.months} field="revenue" cur={cur} />}>
          <Kpi label="Revenue (this month)" value={compact(m.revenue, cur)} hint={`last month ${compact(last.revenue, cur)}`} icon="cart" />
        </KpiPop>
        <KpiPop index={1} detail={<GrossDetail months={data.months} cur={cur} />}>
          <Kpi label="Gross profit" value={compact(m.gross_profit, cur)} hint={`last month ${compact(last.gross_profit, cur)}`} icon="trend" />
        </KpiPop>
        <KpiPop index={2} detail={<ExpenseDetail months={data.months} cats={data.expenses_by_category} cur={cur} />}>
          <Kpi label="Expenses" value={compact(m.expenses, cur)} hint={`last month ${compact(last.expenses, cur)}`} icon="wallet" />
        </KpiPop>
        <KpiPop index={3} detail={<NetDetail m={m} last={last} cur={cur} />}>
          <Kpi label="Net profit" value={compact(m.net_profit, cur)} tone={m.net_profit < 0 ? "danger" : "good"} hint={`last month ${compact(last.net_profit, cur)}`} icon="trend" />
        </KpiPop>
        <KpiPop index={4} detail={<DebtorDetail rows={data.top_debtors} total={data.receivables} cur={cur} />}>
          <Kpi label="Receivables" value={compact(data.receivables, cur)} hint="unpaid customer invoices" icon="users" />
        </KpiPop>
      </div>
      <CashFlow notify={notify} />
      <Card title="Profit and loss" subtitle="Last 12 months">
        <BarChart labels={data.months.map((x) => x.month)} xFormat={monthName} yFormat={(v) => compact(v)}
          series={[
            { name: "Revenue", values: data.months.map((x) => x.revenue), color: "var(--c1)" },
            { name: "Cost of goods", values: data.months.map((x) => x.cogs), color: "var(--c3)" },
            { name: "Expenses", values: data.months.map((x) => x.expenses), color: "var(--c4)" },
            { name: "Net profit", values: data.months.map((x) => x.net_profit), color: "var(--c2)" },
          ]} />
      </Card>
      <div className="grid-2">
        <Card title="Budget utilization (this month)" subtitle="Purchases plus department expenses">
          {data.budget.monthly ? (
            <div className="budget-line">
              <div className="row-between"><strong>Organization</strong><span>{money(data.budget.spent_this_month, cur)} of {money(data.budget.monthly, cur)}</span></div>
              <Meter value={data.budget.utilization_pct} />
            </div>
          ) : <p className="muted">No organization budget set (Settings).</p>}
          {data.departments.map((d) => (
            <div className="budget-line" key={d.id}>
              <div className="row-between"><strong>{d.name}</strong>
                <span>{money(d.spent, cur)}{d.budget ? ` of ${money(d.budget, cur)}` : " (no budget)"}</span></div>
              {d.budget ? <Meter value={d.utilization_pct} /> : null}
            </div>
          ))}
        </Card>
        <div className="stack">
          <Card title="Expenses by category" subtitle="Last 12 months">
            {data.expenses_by_category.length ? <HBars rows={data.expenses_by_category.map((e, i) => ({ label: e.category, value: e.amount, color: `var(--c${(i % 5) + 1})` }))} format={(v) => compact(v, cur)} /> : <Empty title="No expenses yet" />}
          </Card>
          <Card title="Top debtors">
            {data.top_debtors.length === 0 ? <Empty title="No outstanding balances" /> : (
              <table className="table compact"><tbody>{data.top_debtors.map((d) => <tr key={d.id}><td>{d.name}</td><td className="num">{money(d.due, cur)}</td></tr>)}</tbody></table>
            )}
          </Card>
        </div>
      </div>
      <Card title="Record an expense">
        <form className="entry-grid" onSubmit={addExpense}>
          <Field label="Category"><select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{CATS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
          <Field label="Amount" error={err?.fields?.amount}><input type="number" min="0.01" step="0.01" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} required /></Field>
          <Field label="Date" error={err?.fields?.date}><input type="date" max={today()} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
          <Field label="Department"><select value={f.department} onChange={(e) => setF({ ...f, department: e.target.value })}><option value="">—</option>{(depts.data || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
          <Field label="Note"><input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
          <div className="entry-actions"><button className="btn primary">Add expense</button></div>
        </form>
        {err && !Object.keys(err.fields || {}).length && <ErrorBox error={err} />}
        {expenses.data && (
          <table className="table compact">
            <thead><tr><th>Date</th><th>Category</th><th>Department</th><th>Note</th><th className="num">Amount</th></tr></thead>
            <tbody>{expenses.data.slice(0, 12).map((x) => (
              <tr key={x.id}><td>{shortDate(x.date)}</td><td>{CATS.find((c) => c[0] === x.category)?.[1]}</td><td>{x.department_name || "—"}</td><td className="muted small">{x.note}</td><td className="num">{money(x.amount, cur)}</td></tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </>
  );
}

function change(now, before) {
  if (!before) return null;
  return ((now / before) - 1) * 100;
}

function TrendDetail({ title, sub, months, field, cur }) {
  const rows = months.slice(-6);
  return (
    <>
      <PopHead title={title} sub={sub} />
      <table className="table compact">
        <thead><tr><th>Month</th><th className="num">Amount</th><th className="num">vs previous</th></tr></thead>
        <tbody>{rows.map((r, i) => {
          const prev = i ? rows[i - 1][field] : months[months.length - 7]?.[field];
          const c = change(r[field], prev);
          return (<tr key={r.month}><td>{monthName(r.month)}</td><td className="num">{money(r[field], cur)}</td>
            <td className={`num ${c > 0 ? "text-good" : c < 0 ? "text-danger" : ""}`}>{c === null ? "—" : pct(c, 0)}</td></tr>);
        })}</tbody>
      </table>
      <p className="muted small">The current month is still in progress.</p>
    </>
  );
}

function GrossDetail({ months, cur }) {
  return (
    <>
      <PopHead title="Gross profit and margin" sub="Revenue minus the purchase cost of the goods sold" />
      <table className="table compact">
        <thead><tr><th>Month</th><th className="num">Revenue</th><th className="num">Cost of goods</th><th className="num">Gross</th><th className="num">Margin</th></tr></thead>
        <tbody>{months.slice(-6).map((r) => (
          <tr key={r.month}><td>{monthName(r.month)}</td><td className="num">{compact(r.revenue, cur)}</td><td className="num">{compact(r.cogs, cur)}</td>
            <td className="num">{compact(r.gross_profit, cur)}</td><td className="num">{r.revenue ? `${((r.gross_profit / r.revenue) * 100).toFixed(0)}%` : "—"}</td></tr>
        ))}</tbody>
      </table>
    </>
  );
}

function ExpenseDetail({ months, cats, cur }) {
  const total = cats.reduce((a, c) => a + c.amount, 0);
  return (
    <>
      <PopHead title="Expenses" sub="By category over the last 12 months" />
      {cats.length === 0 ? <p className="muted">No expenses recorded.</p> : (
        <table className="table compact">
          <thead><tr><th>Category</th><th className="num">Amount</th><th className="num">Share</th></tr></thead>
          <tbody>{cats.map((c) => <tr key={c.category}><td>{c.category}</td><td className="num">{money(c.amount, cur)}</td>
            <td className="num">{total ? `${((c.amount / total) * 100).toFixed(0)}%` : "—"}</td></tr>)}</tbody>
        </table>
      )}
      <h3>Last 6 months</h3>
      <table className="table compact"><tbody>{months.slice(-6).map((r) => <tr key={r.month}><td>{monthName(r.month)}</td><td className="num">{money(r.expenses, cur)}</td></tr>)}</tbody></table>
    </>
  );
}

function NetDetail({ m, last, cur }) {
  const rows = [["Revenue", "revenue", 1], ["Cost of goods sold", "cogs", -1], ["Gross profit", "gross_profit", 1], ["Expenses", "expenses", -1], ["Net profit", "net_profit", 1]];
  return (
    <>
      <PopHead title="How net profit is calculated" sub="Revenue − cost of goods − expenses" />
      <table className="table compact">
        <thead><tr><th /><th className="num">This month</th><th className="num">Last month</th></tr></thead>
        <tbody>{rows.map(([label, key, sign]) => (
          <tr key={key} className={key.endsWith("profit") ? "strong-row" : ""}><td>{sign < 0 ? "− " : ""}{label}</td>
            <td className={`num ${key === "net_profit" ? (m[key] < 0 ? "text-danger" : "text-good") : ""}`}>{money(m[key], cur)}</td>
            <td className="num">{money(last[key], cur)}</td></tr>
        ))}</tbody>
      </table>
      <p className="muted small">This month is still in progress, so it is usually lower than a full month.</p>
    </>
  );
}

function DebtorDetail({ rows, total, cur }) {
  return (
    <>
      <PopHead title="Unpaid invoices" sub={`${money(total, cur)} outstanding in total`} />
      {rows.length === 0 ? <p className="muted">Everything is paid.</p> : (
        <table className="table compact">
          <thead><tr><th>Customer</th><th className="num">Due</th><th className="num">Share</th></tr></thead>
          <tbody>{rows.map((d) => <tr key={d.id}><td>{d.name}</td><td className="num">{money(d.due, cur)}</td>
            <td className="num">{total ? `${((d.due / total) * 100).toFixed(0)}%` : "—"}</td></tr>)}</tbody>
        </table>
      )}
    </>
  );
}

function CashFlow({ notify }) {
  const { data, error, loading, reload } = useApi("/cashflow/");
  const [cash, setCash] = useState("");
  const [editing, setEditing] = useState(false);
  if (loading && !data) return <Card title="Cash-flow forecast"><Loading /></Card>;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const cur = data.currency;
  const saveCash = async (e) => {
    e.preventDefault();
    try {
      await api("/finance/settings/", { method: "PATCH", body: { cash_on_hand: cash || 0 } });
      setEditing(false);
      notify("Cash on hand updated.");
      reload();
    } catch (ex) {
      notify(ex.message, "danger");
    }
  };
  const labels = ["Today", ...data.weeks.map((w) => w.label)];
  return (
    <Card title="Cash-flow forecast" subtitle="Expected cash in the shop and bank for the next 8 weeks"
      actions={editing ? (
        <form className="inline-form" onSubmit={saveCash} style={{ marginTop: 0 }}>
          <input type="number" placeholder="Cash on hand today" value={cash} onChange={(e) => setCash(e.target.value)} autoFocus />
          <button className="btn primary sm">Save</button><button type="button" className="btn ghost sm" onClick={() => setEditing(false)}>Cancel</button>
        </form>
      ) : (
        <button className="btn ghost sm" onClick={() => { setCash(data.opening); setEditing(true); }}>Cash today: {money(data.opening, cur)} · edit</button>
      )}>
      {!data.cash_set && <p className="explain">Enter today's cash and bank balance (button above) for an accurate forecast.</p>}
      {data.warning && <div className="error-box" style={{ marginBottom: 12 }}><span>{data.warning}</span></div>}
      <div className="grid-2-1">
        <div>
          <LineChart labels={labels} yFormat={(v) => compact(v)}
            series={[{ name: "Expected balance", values: [data.opening, ...data.weeks.map((w) => w.balance)], color: "var(--c1)", dots: true }]} />
        </div>
        <dl className="dl">
          <dt>Cash today</dt><dd>{money(data.opening, cur)}</dd>
          <dt>Money in (8 weeks)</dt><dd className="text-good">{money(data.weeks.reduce((a, w) => a + w.total_in, 0), cur)}</dd>
          <dt>Money out (8 weeks)</dt><dd className="text-danger">{money(data.weeks.reduce((a, w) => a + w.total_out, 0), cur)}</dd>
          <dt>Expected in 8 weeks</dt><dd>{money(data.closing, cur)}</dd>
          <dt>Lowest point</dt><dd className={data.lowest_balance < 0 ? "text-danger" : ""}>{money(data.lowest_balance, cur)}{data.lowest_week ? ` (${data.lowest_week})` : ""}</dd>
        </dl>
      </div>
      <div className="table-wrap">
        <table className="table compact">
          <thead><tr><th>Week</th><th className="num">Cash sales</th><th className="num">Collections</th><th className="num">Purchases</th><th className="num">Expenses</th><th className="num">Net</th><th className="num">Balance</th></tr></thead>
          <tbody>{data.weeks.map((w) => (
            <tr key={w.label}><td>{w.label} <span className="muted small">{shortDate(w.start)}</span></td>
              <td className="num">{compact(w.inflow["Cash sales"], cur)}</td><td className="num">{compact(w.inflow["Collections from customers"], cur)}</td>
              <td className="num">{compact(w.outflow.Purchases, cur)}</td><td className="num">{compact(w.outflow.Expenses, cur)}</td>
              <td className={`num ${w.net < 0 ? "text-danger" : "text-good"}`}>{compact(w.net, cur)}</td>
              <td className={`num ${w.balance < 0 ? "text-danger" : ""}`}><strong>{compact(w.balance, cur)}</strong></td></tr>
          ))}</tbody>
        </table>
      </div>
      <details className="assumptions"><summary>How this is calculated</summary><ul>{data.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></details>
    </Card>
  );
}
