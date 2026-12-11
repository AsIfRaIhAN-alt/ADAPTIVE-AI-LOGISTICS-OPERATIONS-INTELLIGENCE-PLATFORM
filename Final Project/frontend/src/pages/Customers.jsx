import { useState } from "react";
import { api } from "../api.js";
import Icon from "../components/icons.jsx";
import { Badge, Card, Empty, ErrorBox, Field, Loading, Modal, PageHeader, useApi } from "../components/ui.jsx";
import { money, num, shortDate } from "../format.js";

const SEG_TONE = {
  Champions: "good", "Loyal Customers": "good", "Potential Loyalists": "info", "New Customers": "info", Promising: "info",
  "Need Attention": "warn", "About to Sleep": "warn", "At Risk": "danger", "Can't Lose Them": "danger",
  Hibernating: "neutral", Lost: "neutral",
};
export { SEG_TONE };

export default function Customers({ user, notify, go }) {
  const [q, setQ] = useState("");
  const list = useApi(`/customers/${q ? `?q=${encodeURIComponent(q)}` : ""}`, [q]);
  const [editing, setEditing] = useState(null);
  const [history, setHistory] = useState(null);
  const cur = user.organization.currency;
  const canRfm = user.permissions.includes("rfm");

  const openHistory = async (c) => {
    setHistory({ customer: c, invoices: null });
    try {
      setHistory({ customer: c, invoices: await api(`/customers/${c.id}/history/`) });
    } catch (e) {
      setHistory({ customer: c, invoices: [], error: e });
    }
  };

  return (
    <>
      <PageHeader title="Customers" subtitle="Customer profiles, purchase history, outstanding balances and RFM segment.">
        {canRfm && <button className="btn ghost" onClick={() => go("rfm")}><Icon name="target" size={16} /> RFM analysis</button>}
        <button className="btn primary" onClick={() => setEditing({})}><Icon name="plus" size={16} /> Add customer</button>
      </PageHeader>
      <Card actions={<div className="search"><Icon name="search" size={15} /><input placeholder="Name or phone" value={q} onChange={(e) => setQ(e.target.value)} /></div>}>
        {list.loading && !list.data && <Loading />}
        <ErrorBox error={list.error} />
        {list.data && (list.data.length === 0 ? <Empty title="No customers yet" /> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Customer</th><th>Type</th><th>Phone</th><th className="num">Invoices</th><th className="num">Total spent</th><th className="num">Balance due</th><th>Last purchase</th><th>Segment</th><th /></tr></thead>
              <tbody>
                {list.data.map((c) => (
                  <tr key={c.id}>
                    <td><button className="link" onClick={() => openHistory(c)}>{c.name}</button></td>
                    <td>{c.kind}</td><td>{c.phone || "—"}</td>
                    <td className="num">{c.invoices}</td>
                    <td className="num">{money(c.total_spent, cur)}</td>
                    <td className={`num ${num(c.balance) > 0 ? "text-danger" : ""}`}>{num(c.balance) > 0 ? money(c.balance, cur) : "—"}</td>
                    <td>{shortDate(c.last_purchase)}</td>
                    <td>{c.segment ? <Badge tone={SEG_TONE[c.segment]}>{c.segment}</Badge> : <span className="muted small">no purchases</span>}</td>
                    <td className="num"><button className="btn ghost sm" onClick={() => setEditing(c)}>Edit</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </Card>
      {editing && <CustomerForm c={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload(); notify("Customer saved."); }} />}
      {history && (
        <Modal title={history.customer.name} onClose={() => setHistory(null)} wide>
          {!history.invoices ? <Loading /> : history.invoices.length === 0 ? <Empty title="No purchases yet" /> : (
            <table className="table compact">
              <thead><tr><th>Invoice</th><th>Date</th><th>Items</th><th className="num">Total</th><th>Status</th></tr></thead>
              <tbody>
                {history.invoices.map((i) => (
                  <tr key={i.id}>
                    <td>{i.number}</td><td>{shortDate(i.date)}</td>
                    <td className="small">{i.lines.map((l) => `${l.item_name} × ${Number(l.quantity)}`).join(", ")}</td>
                    <td className="num">{money(i.total, cur)}</td>
                    <td><Badge tone={i.status === "paid" ? "good" : "warn"}>{i.status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Modal>
      )}
    </>
  );
}

function CustomerForm({ c, onClose, onSaved }) {
  const [f, setF] = useState({ name: c.name || "", kind: c.kind || "individual", phone: c.phone || "", email: c.email || "", address: c.address || "" });
  const [err, setErr] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault();
    try {
      await api(c.id ? `/customers/${c.id}/` : "/customers/", { method: c.id ? "PATCH" : "POST", body: f });
      onSaved();
    } catch (ex) {
      setErr(ex);
    }
  };
  const fe = err?.fields || {};
  return (
    <Modal title={c.id ? `Edit ${c.name}` : "Add customer"} onClose={onClose}>
      <form onSubmit={save} className="form-grid">
        <Field label="Name" error={fe.name}><input value={f.name} onChange={set("name")} required /></Field>
        <Field label="Type">
          <select value={f.kind} onChange={set("kind")}>
            <option value="individual">Individual</option><option value="student">Student</option><option value="staff">Staff</option><option value="business">Business</option>
          </select>
        </Field>
        <Field label="Phone" error={fe.phone}><input value={f.phone} onChange={set("phone")} /></Field>
        <Field label="Email" error={fe.email}><input type="email" value={f.email} onChange={set("email")} /></Field>
        <Field label="Address" error={fe.address}><input value={f.address} onChange={set("address")} /></Field>
        {err && !Object.keys(fe).length && <div className="span-2"><ErrorBox error={err} /></div>}
        <div className="form-actions span-2">
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button>
          <button className="btn primary">Save</button>
        </div>
      </form>
    </Modal>
  );
}
