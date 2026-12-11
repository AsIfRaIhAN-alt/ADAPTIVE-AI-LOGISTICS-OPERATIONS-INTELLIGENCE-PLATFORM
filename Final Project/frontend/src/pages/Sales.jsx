import { useState } from "react";
import { api } from "../api.js";
import Icon from "../components/icons.jsx";
import { Badge, Card, Empty, ErrorBox, Field, Loading, Modal, PageHeader, Tabs, useApi } from "../components/ui.jsx";
import { fmt, money, num, shortDate, today } from "../format.js";

export default function Sales({ user, notify }) {
  const canEdit = user.permissions.includes("sales_edit");
  const [tab, setTab] = useState(canEdit ? "new" : "list");
  return (
    <>
      <PageHeader title="Sales" subtitle="Create invoices with live stock checks, record payments and review sales history." />
      <Tabs tabs={[...(canEdit ? [{ key: "new", label: "New sale" }] : []), { key: "list", label: "Invoices" }]} value={tab} onChange={setTab} />
      {tab === "new" && canEdit && <NewSale user={user} notify={notify} onDone={() => setTab("list")} />}
      {tab === "list" && <InvoiceList user={user} notify={notify} canEdit={canEdit} />}
    </>
  );
}

function NewSale({ user, notify, onDone }) {
  const items = useApi("/items/?active=1");
  const customers = useApi("/customers/");
  const [customer, setCustomer] = useState("");
  const [newCustomer, setNewCustomer] = useState(null);
  const [date, setDate] = useState(today());
  const [lines, setLines] = useState([{ item: "", quantity: 1, unit_price: "" }]);
  const [discount, setDiscount] = useState("0");
  const [paid, setPaid] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const cur = user.organization.currency;
  const sellable = (items.data || []).filter((i) => num(i.sell_price) > 0 || num(i.stock) > 0);
  const byId = Object.fromEntries((items.data || []).map((i) => [String(i.id), i]));

  const setLine = (idx, key, value) => {
    setLines(lines.map((l, i) => {
      if (i !== idx) return l;
      const next = { ...l, [key]: value };
      if (key === "item" && byId[value]) next.unit_price = byId[value].sell_price;
      return next;
    }));
  };
  const subtotal = lines.reduce((a, l) => a + num(l.quantity) * num(l.unit_price), 0);
  const total = Math.max(0, subtotal - num(discount));

  const submit = async (e) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      let customerId = customer || null;
      if (newCustomer?.name?.trim()) {
        customerId = (await api("/customers/", { method: "POST", body: newCustomer })).id;
      }
      const inv = await api("/invoices/", {
        method: "POST",
        body: {
          customer: customerId, date, discount: discount || 0, note,
          paid_amount: paid === "" ? undefined : paid,
          lines: lines.filter((l) => l.item).map((l) => ({ item: l.item, quantity: l.quantity, unit_price: l.unit_price })),
        },
      });
      notify(`Invoice ${inv.number} saved (${money(inv.total, cur)}).`);
      onDone();
    } catch (ex) {
      setErr(ex);
    } finally {
      setBusy(false);
    }
  };

  if (items.loading && !items.data) return <Loading />;
  return (
    <Card>
      <form onSubmit={submit} className="stack">
        <div className="form-row">
          <Field label="Customer" hint="Leave empty for a walk-in sale (not used in RFM)">
            <select value={customer} onChange={(e) => { setCustomer(e.target.value); setNewCustomer(null); }} disabled={Boolean(newCustomer)}>
              <option value="">Walk-in customer</option>
              {(customers.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}{c.phone ? ` · ${c.phone}` : ""}</option>)}
            </select>
          </Field>
          {newCustomer ? (
            <>
              <Field label="New customer name"><input value={newCustomer.name} onChange={(e) => setNewCustomer({ ...newCustomer, name: e.target.value })} autoFocus /></Field>
              <Field label="Phone"><input value={newCustomer.phone} onChange={(e) => setNewCustomer({ ...newCustomer, phone: e.target.value })} /></Field>
              <button type="button" className="btn ghost align-end" onClick={() => setNewCustomer(null)}>Cancel</button>
            </>
          ) : (
            <button type="button" className="btn ghost align-end" onClick={() => { setNewCustomer({ name: "", phone: "", kind: "individual" }); setCustomer(""); }}>
              <Icon name="plus" size={15} /> New customer
            </button>
          )}
          <Field label="Date"><input type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} /></Field>
        </div>

        <table className="table lines">
          <thead><tr><th>Item</th><th className="num">In stock</th><th className="num">Qty</th><th className="num">Unit price</th><th className="num">Line total</th><th /></tr></thead>
          <tbody>
            {lines.map((l, i) => {
              const it = byId[l.item];
              const over = it && num(l.quantity) > num(it.stock);
              return (
                <tr key={i}>
                  <td>
                    <select value={l.item} onChange={(e) => setLine(i, "item", e.target.value)} required={i === 0}>
                      <option value="">Choose item…</option>
                      {sellable.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                  </td>
                  <td className={`num ${over ? "text-danger" : ""}`}>{it ? `${fmt(it.stock, 1)} ${it.unit}` : "—"}</td>
                  <td className="num"><input className="qty" type="number" min="0.01" step="0.01" value={l.quantity} onChange={(e) => setLine(i, "quantity", e.target.value)} /></td>
                  <td className="num"><input className="qty" type="number" min="0" step="0.01" value={l.unit_price} onChange={(e) => setLine(i, "unit_price", e.target.value)} /></td>
                  <td className="num">{money(num(l.quantity) * num(l.unit_price), cur, 2)}</td>
                  <td className="num">{lines.length > 1 && <button type="button" className="icon-btn" onClick={() => setLines(lines.filter((_, k) => k !== i))} aria-label="Remove line"><Icon name="x" size={15} /></button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div>
          <button type="button" className="btn ghost sm" onClick={() => setLines([...lines, { item: "", quantity: 1, unit_price: "" }])}>
            <Icon name="plus" size={14} /> Add line
          </button>
        </div>
        <div className="totals">
          <Field label="Note"><input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          <Field label="Discount"><input type="number" min="0" step="0.01" value={discount} onChange={(e) => setDiscount(e.target.value)} /></Field>
          <Field label="Paid now" hint="Empty = paid in full"><input type="number" min="0" step="0.01" value={paid} placeholder={String(total)} onChange={(e) => setPaid(e.target.value)} /></Field>
          <div className="total-box"><span>Total</span><strong>{money(total, cur, 2)}</strong></div>
        </div>
        <ErrorBox error={err} />
        <div className="form-actions"><button className="btn primary" disabled={busy}>{busy ? "Saving…" : "Save invoice"}</button></div>
      </form>
    </Card>
  );
}

function InvoiceList({ user, notify, canEdit }) {
  const [q, setQ] = useState("");
  const [unpaid, setUnpaid] = useState(false);
  const path = `/invoices/?limit=150${unpaid ? "&status=unpaid" : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}`;
  const list = useApi(path, [path]);
  const [open, setOpen] = useState(null);
  const cur = user.organization.currency;
  return (
    <Card actions={<>
      <div className="search"><Icon name="search" size={15} /><input placeholder="Invoice or customer" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <label className="check"><input type="checkbox" checked={unpaid} onChange={(e) => setUnpaid(e.target.checked)} /> Unpaid only</label>
    </>}>
      {list.loading && !list.data && <Loading />}
      <ErrorBox error={list.error} />
      {list.data && (list.data.length === 0 ? <Empty title="No invoices found" /> : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Invoice</th><th>Date</th><th>Customer</th><th className="num">Items</th><th className="num">Total</th><th className="num">Balance</th><th>Status</th></tr></thead>
            <tbody>
              {list.data.map((i) => (
                <tr key={i.id} className="clickable" onClick={() => setOpen(i)}>
                  <td><strong>{i.number}</strong></td><td>{shortDate(i.date)}</td><td>{i.customer_name || "Walk-in"}</td>
                  <td className="num">{i.lines.length}</td><td className="num">{money(i.total, cur)}</td>
                  <td className="num">{num(i.balance) ? money(i.balance, cur) : "—"}</td>
                  <td><Badge tone={i.status === "paid" ? "good" : i.status === "partial" ? "warn" : "danger"}>{i.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      {open && <InvoiceModal inv={open} cur={cur} canEdit={canEdit} onClose={() => setOpen(null)}
        onChanged={(updated) => { setOpen(updated); list.reload(); notify("Payment recorded."); }}
        onDeleted={() => { setOpen(null); list.reload(); notify("Invoice deleted; stock returned."); }} />}
    </Card>
  );
}

function InvoiceModal({ inv, cur, canEdit, onClose, onChanged, onDeleted }) {
  const [amount, setAmount] = useState("");
  const [err, setErr] = useState(null);
  const pay = async (e) => {
    e.preventDefault();
    try {
      onChanged(await api(`/invoices/${inv.id}/pay/`, { method: "POST", body: { amount } }));
      setAmount("");
    } catch (ex) {
      setErr(ex);
    }
  };
  const del = async () => {
    if (!window.confirm(`Delete invoice ${inv.number}? Its items go back into stock.`)) return;
    try {
      await api(`/invoices/${inv.id}/`, { method: "DELETE" });
      onDeleted();
    } catch (ex) {
      setErr(ex);
    }
  };
  return (
    <Modal title={`Invoice ${inv.number}`} onClose={onClose} wide>
      <div className="invoice">
        <div className="invoice-head">
          <div><span className="muted small">Customer</span><strong>{inv.customer_name || "Walk-in customer"}</strong></div>
          <div><span className="muted small">Date</span><strong>{shortDate(inv.date)}</strong></div>
          <div><span className="muted small">Status</span><Badge tone={inv.status === "paid" ? "good" : "warn"}>{inv.status}</Badge></div>
        </div>
        <table className="table compact">
          <thead><tr><th>Item</th><th className="num">Qty</th><th className="num">Price</th><th className="num">Total</th></tr></thead>
          <tbody>
            {inv.lines.map((l) => <tr key={l.id}><td>{l.item_name}</td><td className="num">{fmt(l.quantity, 2)} {l.unit}</td><td className="num">{money(l.unit_price, cur, 2)}</td><td className="num">{money(l.line_total, cur, 2)}</td></tr>)}
          </tbody>
          <tfoot>
            {num(inv.discount) > 0 && <tr><td colSpan="3">Discount</td><td className="num">−{money(inv.discount, cur, 2)}</td></tr>}
            <tr><td colSpan="3"><strong>Total</strong></td><td className="num"><strong>{money(inv.total, cur, 2)}</strong></td></tr>
            <tr><td colSpan="3">Paid</td><td className="num">{money(inv.paid_amount, cur, 2)}</td></tr>
            <tr><td colSpan="3">Balance</td><td className="num">{money(inv.balance, cur, 2)}</td></tr>
          </tfoot>
        </table>
        {inv.note && <p className="muted">{inv.note}</p>}
        {canEdit && (
          <div className="form-actions spread">
            <button className="btn ghost danger" onClick={del}>Delete invoice</button>
            <div className="inline-actions">
              <button className="btn ghost" onClick={() => window.print()}>Print</button>
              {num(inv.balance) > 0 && (
                <form className="inline-form" onSubmit={pay}>
                  <input type="number" min="0.01" step="0.01" max={inv.balance} placeholder={`Up to ${inv.balance}`} value={amount} onChange={(e) => setAmount(e.target.value)} required />
                  <button className="btn primary">Record payment</button>
                </form>
              )}
            </div>
          </div>
        )}
        <ErrorBox error={err} />
      </div>
    </Modal>
  );
}
