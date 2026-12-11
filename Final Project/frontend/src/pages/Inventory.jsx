import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { LineChart } from "../components/Charts.jsx";
import Icon from "../components/icons.jsx";
import { Badge, Card, Empty, ErrorBox, Field, Loading, Modal, PageHeader, Tabs, useApi } from "../components/ui.jsx";
import { fmt, money, monthName, shortDate, today } from "../format.js";

export default function Inventory({ user, notify, params }) {
  const [tab, setTab] = useState(params.tab || "items");
  const canEdit = user.permissions.includes("inventory_edit");
  return (
    <>
      <PageHeader title="Inventory" subtitle="Items, suppliers and supplier price lists. Stock is calculated from purchases, sales, issues and counts." />
      <Tabs tabs={[{ key: "items", label: "Items" }, { key: "suppliers", label: "Suppliers" }, { key: "prices", label: "Supplier prices" }]}
        value={tab} onChange={setTab} />
      {tab === "items" && <Items canEdit={canEdit} notify={notify} currency={user.organization.currency} />}
      {tab === "suppliers" && <Suppliers canEdit={canEdit} notify={notify} />}
      {tab === "prices" && <Prices canEdit={canEdit} notify={notify} user={user} initialItem={params.item} />}
    </>
  );
}

function Items({ canEdit, notify, currency }) {
  const items = useApi("/items/");
  const cats = useApi("/categories/");
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState(null);
  const shown = (items.data || []).filter((i) => i.name.toLowerCase().includes(q.toLowerCase()) ||
    (i.category_name || "").toLowerCase().includes(q.toLowerCase()));
  return (
    <Card title={`Items (${items.data ? items.data.length : "…"})`}
      actions={<>
        <div className="search"><Icon name="search" size={15} /><input placeholder="Search items" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        {canEdit && <button className="btn primary" onClick={() => setEditing({})}><Icon name="plus" size={16} /> Add item</button>}
      </>}>
      {items.loading && !items.data && <Loading />}
      <ErrorBox error={items.error} onRetry={items.reload} />
      {items.data && (shown.length === 0 ? <Empty title="No items">Add an item or import a CSV.</Empty> : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Item</th><th>Category</th><th className="num">Stock</th><th className="num">Sell price</th><th className="num">Shelf life</th><th className="num">Max stock</th><th /></tr></thead>
            <tbody>
              {shown.map((i) => (
                <tr key={i.id} className={i.is_active ? "" : "inactive"}>
                  <td><strong>{i.name}</strong>{i.sku && <span className="muted small"> · {i.sku}</span>}{!i.is_active && <Badge>inactive</Badge>}</td>
                  <td>{i.category_name || "—"}</td>
                  <td className="num">{fmt(i.stock, 1)} {i.unit}</td>
                  <td className="num">{Number(i.sell_price) ? money(i.sell_price, currency) : "—"}</td>
                  <td className="num">{i.shelf_life_days ? `${i.shelf_life_days} d` : "—"}</td>
                  <td className="num">{i.max_stock ? fmt(i.max_stock) : "—"}</td>
                  <td className="num">{canEdit && <button className="btn ghost sm" onClick={() => setEditing(i)}>Edit</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      {editing && <ItemForm item={editing} categories={cats.data || []} onClose={() => setEditing(null)}
        onSaved={() => { setEditing(null); items.reload(); cats.reload(); notify("Item saved."); }} />}
    </Card>
  );
}

function ItemForm({ item, categories, onClose, onSaved }) {
  const [f, setF] = useState({
    name: item.name || "", sku: item.sku || "", category: item.category || "", unit: item.unit || "pcs",
    sell_price: item.sell_price || "0", shelf_life_days: item.shelf_life_days || "", max_stock: item.max_stock || "",
    is_active: item.is_active ?? true, new_category: "", market_watch: item.market_watch ?? true, market_hint: item.market_hint || "",
  });
  const [err, setErr] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const save = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      let category = f.category || null;
      if (f.new_category.trim()) {
        category = (await api("/categories/", { method: "POST", body: { name: f.new_category.trim() } })).id;
      }
      const body = {
        name: f.name, sku: f.sku, category, unit: f.unit, sell_price: f.sell_price || 0, is_active: f.is_active,
        market_watch: f.market_watch, market_hint: f.market_hint,
        shelf_life_days: f.shelf_life_days || null, max_stock: f.max_stock || null,
      };
      await api(item.id ? `/items/${item.id}/` : "/items/", { method: item.id ? "PATCH" : "POST", body });
      onSaved();
    } catch (ex) {
      setErr(ex);
    }
  };
  const fe = err?.fields || {};
  return (
    <Modal title={item.id ? `Edit ${item.name}` : "Add item"} onClose={onClose}>
      <form onSubmit={save} className="form-grid">
        <Field label="Name (Bangla or English)" error={fe.name}><input value={f.name} onChange={set("name")} required /></Field>
        <Field label="SKU / code" error={fe.sku}><input value={f.sku} onChange={set("sku")} /></Field>
        <Field label="Category">
          <select value={f.category} onChange={set("category")}>
            <option value="">—</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </Field>
        <Field label="…or new category"><input value={f.new_category} onChange={set("new_category")} /></Field>
        <Field label="Unit" error={fe.unit}><input value={f.unit} onChange={set("unit")} /></Field>
        <Field label="Selling price (0 if not sold)" error={fe.sell_price}><input type="number" min="0" step="0.01" value={f.sell_price} onChange={set("sell_price")} /></Field>
        <Field label="Shelf life (days)" hint="Leave empty if it does not expire" error={fe.shelf_life_days}><input type="number" min="1" value={f.shelf_life_days} onChange={set("shelf_life_days")} /></Field>
        <Field label="Storage capacity" error={fe.max_stock}><input type="number" min="1" value={f.max_stock} onChange={set("max_stock")} /></Field>
        <label className="check span-2"><input type="checkbox" checked={f.is_active} onChange={set("is_active")} /> Active (included in forecasts and plans)</label>
        <label className="check span-2"><input type="checkbox" checked={f.market_watch} onChange={set("market_watch")} /> AI market watch: research this item's market price and demand on the web every week</label>
        {f.market_watch && <div className="span-2"><Field label="Search hint (optional)" hint="Brand, size or local name to help the search, e.g. 'Fresh brand 1 litre'" error={fe.market_hint}><input value={f.market_hint} onChange={set("market_hint")} /></Field></div>}
        {err && !Object.keys(fe).length && <div className="span-2"><ErrorBox error={err} /></div>}
        <div className="form-actions span-2">
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button>
          <button className="btn primary">Save</button>
        </div>
      </form>
    </Modal>
  );
}

function Suppliers({ canEdit, notify }) {
  const sup = useApi("/suppliers/");
  const [editing, setEditing] = useState(null);
  return (
    <Card title="Suppliers" subtitle="Delivery time and quality are used when choosing a supplier"
      actions={canEdit && <button className="btn primary" onClick={() => setEditing({})}><Icon name="plus" size={16} /> Add supplier</button>}>
      {sup.loading && !sup.data && <Loading />}
      <ErrorBox error={sup.error} />
      {sup.data && (
        <table className="table">
          <thead><tr><th>Supplier</th><th>Type</th><th>Phone</th><th className="num">Delivery</th><th>Quality</th><th /></tr></thead>
          <tbody>
            {sup.data.map((s) => (
              <tr key={s.id}>
                <td><strong>{s.name}</strong></td><td>{s.kind}</td><td>{s.phone || "—"}</td>
                <td className="num">{s.delivery_days} days</td><td>{"★".repeat(s.quality_rating)}{"☆".repeat(5 - s.quality_rating)}</td>
                <td className="num">{canEdit && <button className="btn ghost sm" onClick={() => setEditing(s)}>Edit</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editing && <SupplierForm s={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); sup.reload(); notify("Supplier saved."); }} />}
    </Card>
  );
}

function SupplierForm({ s, onClose, onSaved }) {
  const [f, setF] = useState({ name: s.name || "", kind: s.kind || "dealer", phone: s.phone || "", email: s.email || "",
    delivery_days: s.delivery_days ?? 3, quality_rating: s.quality_rating ?? 3 });
  const [err, setErr] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault();
    try {
      await api(s.id ? `/suppliers/${s.id}/` : "/suppliers/", { method: s.id ? "PATCH" : "POST", body: f });
      onSaved();
    } catch (ex) {
      setErr(ex);
    }
  };
  const fe = err?.fields || {};
  return (
    <Modal title={s.id ? `Edit ${s.name}` : "Add supplier"} onClose={onClose}>
      <form onSubmit={save} className="form-grid">
        <Field label="Name" error={fe.name}><input value={f.name} onChange={set("name")} required /></Field>
        <Field label="Type">
          <select value={f.kind} onChange={set("kind")}>
            <option value="corporate">Corporate</option><option value="dealer">Dealer</option><option value="other">Other</option>
          </select>
        </Field>
        <Field label="Phone" error={fe.phone}><input value={f.phone} onChange={set("phone")} /></Field>
        <Field label="Email" error={fe.email}><input type="email" value={f.email} onChange={set("email")} /></Field>
        <Field label="Delivery time (days)" error={fe.delivery_days}><input type="number" min="0" value={f.delivery_days} onChange={set("delivery_days")} /></Field>
        <Field label="Quality (1–5)" error={fe.quality_rating}><input type="number" min="1" max="5" value={f.quality_rating} onChange={set("quality_rating")} /></Field>
        {err && !Object.keys(fe).length && <div className="span-2"><ErrorBox error={err} /></div>}
        <div className="form-actions span-2">
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button>
          <button className="btn primary">Save</button>
        </div>
      </form>
    </Modal>
  );
}

const PALETTE = ["var(--c1)", "var(--c3)", "var(--c2)", "var(--c4)", "var(--c5)"];

function Prices({ canEdit, notify, user, initialItem }) {
  const items = useApi("/items/?active=1");
  const sups = useApi("/suppliers/");
  const [item, setItem] = useState(initialItem || "");
  useEffect(() => {
    if (!item && items.data?.length) setItem(String(items.data[0].id));
  }, [items.data, item]);
  const canCompare = user.permissions.includes("recommendations");
  const compare = useApi(item && canCompare ? `/recommendations/suppliers/${item}/` : null, [item]);
  const prices = useApi(item ? `/prices/?item=${item}&limit=40` : null, [item]);
  const [f, setF] = useState({ supplier: "", unit_price: "", date: today() });
  const [err, setErr] = useState(null);
  const cur = user.organization.currency;

  const add = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      await api("/prices/", { method: "POST", body: { ...f, item } });
      setF({ ...f, unit_price: "" });
      prices.reload();
      compare.reload();
      notify("Price recorded.");
    } catch (ex) {
      setErr(ex);
    }
  };
  const chart = useMemo(() => compare.data?.history, [compare.data]);

  return (
    <div className="stack">
      <Card>
        <div className="toolbar">
          <Field label="Item">
            <select value={item} onChange={(e) => setItem(e.target.value)}>
              {(items.data || []).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select>
          </Field>
          {canEdit && (
            <form className="inline-form" onSubmit={add}>
              <Field label="Supplier" error={err?.fields?.supplier}>
                <select value={f.supplier} onChange={(e) => setF({ ...f, supplier: e.target.value })} required>
                  <option value="">Choose…</option>
                  {(sups.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </Field>
              <Field label="Unit price" error={err?.fields?.unit_price}><input type="number" min="0" step="0.01" value={f.unit_price} onChange={(e) => setF({ ...f, unit_price: e.target.value })} required /></Field>
              <Field label="Date" error={err?.fields?.date}><input type="date" value={f.date} max={today()} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
              <button className="btn primary">Add price</button>
            </form>
          )}
        </div>
        {err && !Object.keys(err.fields || {}).length && <ErrorBox error={err} />}
      </Card>
      {canCompare && compare.data && (
        <div className="grid-2-1">
          <Card title="Price history by supplier">
            {chart && chart.labels.length > 1 ? (
              <LineChart labels={chart.labels} xFormat={monthName} yFormat={(v) => money(v, cur)}
                series={chart.series.map((s, i) => ({ name: s.name, values: s.values, color: PALETTE[i % PALETTE.length] }))} />
            ) : <Empty title="Not enough price history" />}
          </Card>
          <Card title="Current offers" subtitle="Ranked by price, delivery time and quality">
            {compare.data.suppliers.length === 0 ? <Empty title="No prices yet" /> : (
              <table className="table compact">
                <thead><tr><th>Supplier</th><th className="num">Price</th><th className="num">Delivery</th></tr></thead>
                <tbody>
                  {compare.data.suppliers.map((s, i) => (
                    <tr key={s.id}>
                      <td>{i === 0 && <Badge tone="good">best</Badge>} {s.name} {s.cheapest && <Badge tone="info">cheapest</Badge>}
                        {s.stale && <Badge tone="warn" title="Older than 90 days">old</Badge>}</td>
                      <td className="num">{money(s.price, cur, 2)}</td>
                      <td className="num">{s.delivery_days} d</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      )}
      <Card title="Recent price records">
        {prices.data && (
          <table className="table compact">
            <thead><tr><th>Date</th><th>Supplier</th><th className="num">Unit price</th></tr></thead>
            <tbody>{prices.data.map((p) => <tr key={p.id}><td>{shortDate(p.date)}</td><td>{p.supplier_name}</td><td className="num">{money(p.unit_price, cur, 2)}</td></tr>)}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
