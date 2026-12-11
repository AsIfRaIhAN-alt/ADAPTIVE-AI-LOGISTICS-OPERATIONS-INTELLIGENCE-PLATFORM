import { useState } from "react";
import { api } from "../api.js";
import Icon from "../components/icons.jsx";
import { Badge, Card, Empty, ErrorBox, Loading, Modal, PageHeader, Tabs, useApi } from "../components/ui.jsx";
import { fmt, money, shortDate } from "../format.js";

const STATUS_TONE = { draft: "info", sent: "warn", received: "good", cancelled: "neutral" };

export default function PurchaseOrders({ user, notify, go }) {
  const [status, setStatus] = useState("");
  const list = useApi(`/purchase-orders/${status ? `?status=${status}` : ""}`, [status]);
  const [open, setOpen] = useState(null);
  const cur = user.organization.currency;
  const canEdit = user.permissions.includes("decide");
  const all = list.data || [];
  return (
    <>
      <PageHeader title="Purchase orders" subtitle="Orders created from the purchase plan in one click. Send them to suppliers on WhatsApp or email, then mark them received to update stock.">
        {user.permissions.includes("recommendations") && (
          <button className="btn primary" onClick={() => go("recommendations")}><Icon name="bulb" size={16} /> Go to purchase plan</button>
        )}
      </PageHeader>
      <Card pad={false} actions={
        <Tabs value={status} onChange={setStatus} tabs={[
          { key: "", label: "All" }, { key: "draft", label: "Draft" }, { key: "sent", label: "Sent" },
          { key: "received", label: "Received" }, { key: "cancelled", label: "Cancelled" }]} />}>
        {list.loading && !list.data && <Loading />}
        <ErrorBox error={list.error} onRetry={list.reload} />
        {list.data && (all.length === 0 ? (
          <Empty title="No purchase orders yet">Open the purchase plan and click <b>Create purchase orders</b>.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Order</th><th>Supplier</th><th className="num">Items</th><th className="num">Total</th><th>Expected</th><th>Status</th><th>Created</th></tr></thead>
              <tbody>{all.map((po) => (
                <tr key={po.id} className="clickable" onClick={() => setOpen(po)}>
                  <td><strong>{po.number}</strong></td>
                  <td>{po.supplier?.name || "No supplier"}</td>
                  <td className="num">{po.lines.length}</td>
                  <td className="num">{money(po.total, cur)}</td>
                  <td>{shortDate(po.expected_date)}</td>
                  <td><Badge tone={STATUS_TONE[po.status]}>{po.status}</Badge></td>
                  <td className="muted small">{shortDate(po.created_at)}{po.created_by ? ` · ${po.created_by}` : ""}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ))}
      </Card>
      {open && <OrderModal po={open} cur={cur} user={user} canEdit={canEdit} onClose={() => setOpen(null)}
        onChanged={(po, msg) => { setOpen(po); list.reload(); if (msg) notify(msg); }}
        onDeleted={() => { setOpen(null); list.reload(); notify("Draft order deleted."); }} />}
    </>
  );
}

export function OrderModal({ po, cur, user, canEdit, onClose, onChanged, onDeleted }) {
  const [lines, setLines] = useState(po.lines.map((l) => ({ ...l, received: l.quantity })));
  const [mode, setMode] = useState("view");
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const openOrder = ["draft", "sent"].includes(po.status);
  const canReceive = user.permissions.includes("inventory_edit");
  const total = lines.reduce((a, l) => a + Number(l.quantity || 0) * Number(l.unit_price || 0), 0);

  const call = async (fn, msg) => {
    setBusy(true);
    setErr(null);
    try {
      const res = await fn();
      if (res) onChanged(res, msg);
      return res;
    } catch (e) {
      setErr(e);
      return null;
    } finally {
      setBusy(false);
    }
  };
  const save = () => call(() => api(`/purchase-orders/${po.id}/`, { method: "PATCH", body: { lines: lines.map((l) => ({ id: l.id, quantity: l.quantity, unit_price: l.unit_price, remove: l.remove })) } }), "Order updated.")
    .then((r) => r && setMode("view"));
  const send = async (channel) => {
    const url = channel === "email" ? po.email_url : po.whatsapp_url;
    window.open(url, "_blank", "noopener");
    if (po.status === "draft") await call(() => api(`/purchase-orders/${po.id}/send/`, { method: "POST" }), "Order marked as sent.");
  };
  const receive = () => call(() => api(`/purchase-orders/${po.id}/receive/`, { method: "POST", body: { lines: lines.map((l) => ({ id: l.id, received_qty: l.received })) } }), "Goods received: stock updated.")
    .then((r) => r && setMode("view"));
  const cancel = () => window.confirm(`Cancel order ${po.number}?`) && call(() => api(`/purchase-orders/${po.id}/`, { method: "PATCH", body: { status: "cancelled" } }), "Order cancelled.");
  const del = async () => {
    if (!window.confirm(`Delete draft ${po.number}?`)) return;
    try {
      await api(`/purchase-orders/${po.id}/`, { method: "DELETE" });
      onDeleted();
    } catch (e) {
      setErr(e);
    }
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(po.message);
      onChanged(po, "Order text copied.");
    } catch {
      setErr(new Error("Copy failed; select the text and copy it manually."));
    }
  };

  return (
    <Modal title={`Purchase order ${po.number}`} onClose={onClose} wide>
      <div className="invoice po-print">
        <div className="invoice-head">
          <div><span className="muted small">Supplier</span><strong>{po.supplier?.name || "No supplier"}</strong>{po.supplier?.phone && <span className="small">{po.supplier.phone}</span>}</div>
          <div><span className="muted small">Expected delivery</span><strong>{shortDate(po.expected_date)}</strong></div>
          <div><span className="muted small">Status</span><Badge tone={STATUS_TONE[po.status]}>{po.status}</Badge></div>
          <div><span className="muted small">From</span><strong>{user.organization.name}</strong></div>
        </div>
        <table className="table compact">
          <thead><tr><th>Item</th><th className="num">Quantity</th><th className="num">Unit price</th><th className="num">Total</th>{mode === "receive" && <th className="num">Received</th>}{po.status === "received" && <th className="num">Received</th>}{mode === "edit" && <th />}</tr></thead>
          <tbody>{lines.filter((l) => !l.remove).map((l) => (
            <tr key={l.id}>
              <td>{l.item}</td>
              <td className="num">{mode === "edit" ? <input className="qty" type="number" min="0.01" step="any" value={l.quantity} onChange={(e) => setLines(lines.map((x) => x.id === l.id ? { ...x, quantity: e.target.value } : x))} /> : `${fmt(l.quantity, 2)} ${l.unit}`}</td>
              <td className="num">{mode === "edit" ? <input className="qty" type="number" min="0" step="any" value={l.unit_price} onChange={(e) => setLines(lines.map((x) => x.id === l.id ? { ...x, unit_price: e.target.value } : x))} /> : money(l.unit_price, cur, 2)}</td>
              <td className="num">{money(Number(l.quantity) * Number(l.unit_price), cur)}</td>
              {mode === "receive" && <td className="num"><input className="qty" type="number" min="0" step="any" value={l.received} onChange={(e) => setLines(lines.map((x) => x.id === l.id ? { ...x, received: e.target.value } : x))} /></td>}
              {po.status === "received" && <td className="num">{fmt(l.received_qty, 2)}</td>}
              {mode === "edit" && <td className="num"><button className="icon-btn" onClick={() => setLines(lines.map((x) => x.id === l.id ? { ...x, remove: true } : x))} aria-label="Remove line"><Icon name="x" size={14} /></button></td>}
            </tr>
          ))}</tbody>
          <tfoot><tr><td colSpan="3"><strong>Total</strong></td><td className="num"><strong>{money(total, cur)}</strong></td></tr></tfoot>
        </table>
        {mode === "receive" && <p className="explain">Enter what actually arrived. A purchase is recorded for each item at the order price, and stock goes up.</p>}
        <ErrorBox error={err} />
        <div className="form-actions spread">
          <div className="inline-actions">
            {canEdit && po.status === "draft" && mode === "view" && <button className="btn ghost danger" onClick={del}>Delete</button>}
            {canEdit && po.status === "sent" && mode === "view" && <button className="btn ghost danger" onClick={cancel}>Cancel order</button>}
          </div>
          <div className="inline-actions">
            {mode === "view" && <>
              <button className="btn ghost" onClick={() => window.print()}><Icon name="print" size={15} /> Print / PDF</button>
              <button className="btn ghost" onClick={copy}>Copy text</button>
              {openOrder && canEdit && po.status === "draft" && <button className="btn ghost" onClick={() => setMode("edit")}>Edit</button>}
              {openOrder && canEdit && po.email_url && <button className="btn ghost" onClick={() => send("email")}>Email</button>}
              {openOrder && canEdit && <button className="btn primary" disabled={busy} onClick={() => send("whatsapp")}><Icon name="send" size={15} /> Send on WhatsApp</button>}
              {openOrder && canReceive && <button className="btn primary" onClick={() => setMode("receive")}>Mark received</button>}
            </>}
            {mode !== "view" && <button className="btn ghost" onClick={() => { setMode("view"); setLines(po.lines.map((l) => ({ ...l, received: l.quantity }))); }}>Back</button>}
            {mode === "edit" && <button className="btn primary" disabled={busy} onClick={save}>Save changes</button>}
            {mode === "receive" && <button className="btn primary" disabled={busy} onClick={receive}>Confirm received</button>}
          </div>
        </div>
      </div>
    </Modal>
  );
}

/** Confirmation for the one-click button on the purchase plan. */
export function CreateOrdersModal({ items, cur, onClose, onDone }) {
  const [scope, setScope] = useState("all");
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const rows = items.filter((p) => p.quantity > 0 && (scope === "all" || p.within_budget !== false));
  const groups = {};
  rows.forEach((p) => {
    const k = p.supplier?.name || "No supplier price";
    groups[k] = groups[k] || { items: 0, cost: 0 };
    groups[k].items += 1;
    groups[k].cost += p.estimated_cost || 0;
  });
  const create = async () => {
    setBusy(true);
    setErr(null);
    try {
      onDone(await api("/purchase-orders/", { method: "POST", body: { within_budget_only: scope === "budget" } }));
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal title="Create purchase orders" onClose={onClose}>
      <div className="stack">
        <p>One draft order per supplier is created from the recommended quantities. You can review, edit and send each one.</p>
        <div className="segmented">
          <button type="button" className={scope === "all" ? "active" : ""} onClick={() => setScope("all")}>Everything recommended</button>
          <button type="button" className={scope === "budget" ? "active" : ""} onClick={() => setScope("budget")}>Only what fits the budget</button>
        </div>
        {rows.length === 0 ? <Empty title="Nothing to order" /> : (
          <table className="table compact">
            <thead><tr><th>Supplier</th><th className="num">Items</th><th className="num">Total</th></tr></thead>
            <tbody>{Object.entries(groups).map(([name, g]) => <tr key={name}><td>{name}</td><td className="num">{g.items}</td><td className="num">{money(g.cost, cur)}</td></tr>)}</tbody>
            <tfoot><tr><td><strong>{Object.keys(groups).length} order(s)</strong></td><td className="num">{rows.length}</td><td className="num"><strong>{money(rows.reduce((a, p) => a + (p.estimated_cost || 0), 0), cur)}</strong></td></tr></tfoot>
          </table>
        )}
        <p className="muted small">Items already on order are not ordered twice: the plan subtracts open orders automatically.</p>
        <ErrorBox error={err} />
        <div className="form-actions">
          <button className="btn ghost" onClick={onClose}>Cancel</button>
          <button className="btn primary" disabled={busy || rows.length === 0} onClick={create}>{busy ? "Creating…" : `Create ${Object.keys(groups).length} order(s)`}</button>
        </div>
      </div>
    </Modal>
  );
}
