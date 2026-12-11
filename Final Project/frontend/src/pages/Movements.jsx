import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Badge, Card, Empty, ErrorBox, Field, Loading, PageHeader, Tabs, useApi } from "../components/ui.jsx";
import { fmt, money, shortDate, today } from "../format.js";

const KIND_LABEL = { purchase: "Purchase", consumption: "Issue / consumption", count: "Stock count" };
const KIND_TONE = { purchase: "good", consumption: "info", count: "neutral" };

export default function Movements({ user, notify, params }) {
  const canEdit = user.permissions.includes("inventory_edit");
  const [filter, setFilter] = useState("");
  const list = useApi(`/transactions/?limit=150${filter ? `&kind=${filter}` : ""}`, [filter]);
  const items = useApi("/items/?active=1");
  const sups = useApi("/suppliers/");
  const depts = useApi("/departments/");
  const empty = { kind: "purchase", item: "", quantity: "", unit_cost: "", supplier: "", department: "", date: today(), note: "" };
  const [f, setF] = useState(empty);
  const [editing, setEditing] = useState(null);
  const [err, setErr] = useState(null);
  const cur = user.organization.currency;

  useEffect(() => {
    if (params.item) {
      setF((x) => ({ ...x, kind: "purchase", item: params.item, quantity: params.qty || "", supplier: params.supplier || "",
        unit_cost: params.price || "", note: params.qty ? "From purchase plan" : "" }));
    }
  }, [params.item, params.qty, params.supplier, params.price]);

  const set = (k) => (e) => {
    const value = e.target.value;
    setF((x) => {
      const next = { ...x, [k]: value };
      if (k === "kind" && value !== "purchase") { next.unit_cost = ""; next.supplier = ""; }
      return next;
    });
  };

  const submit = async (e) => {
    e.preventDefault();
    setErr(null);
    const body = { ...f, supplier: f.supplier || null, department: f.department || null, unit_cost: f.unit_cost === "" ? null : f.unit_cost };
    try {
      await api(editing ? `/transactions/${editing}/` : "/transactions/", { method: editing ? "PATCH" : "POST", body });
      notify(editing ? "Movement updated; stock recalculated." : `${KIND_LABEL[f.kind]} recorded.`);
      setF({ ...empty, kind: f.kind, date: f.date });
      setEditing(null);
      list.reload();
    } catch (ex) {
      setErr(ex);
    }
  };

  const edit = (t) => {
    setEditing(t.id);
    setF({ kind: t.kind, item: String(t.item), quantity: t.quantity, unit_cost: t.unit_cost ?? "", supplier: t.supplier ? String(t.supplier) : "",
      department: t.department ? String(t.department) : "", date: t.date, note: t.note || "" });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const remove = async (t) => {
    if (!window.confirm(`Delete this ${KIND_LABEL[t.kind].toLowerCase()} of ${t.item_name}?`)) return;
    try {
      await api(`/transactions/${t.id}/`, { method: "DELETE" });
      notify("Deleted.");
      list.reload();
    } catch (ex) {
      notify(ex.message, "danger");
    }
  };

  const fe = err?.fields || {};
  const selected = (items.data || []).find((i) => String(i.id) === String(f.item));

  return (
    <>
      <PageHeader title="Purchases & stock" subtitle="Record purchases, issues to departments and physical stock counts. Quick entry from paper bills: only item, quantity and date are required." />
      {canEdit && (
        <Card title={editing ? "Edit movement" : "New entry"}>
          <form className="entry-grid" onSubmit={submit}>
            <Field label="Type">
              <select value={f.kind} onChange={set("kind")} disabled={Boolean(editing)}>
                <option value="purchase">Purchase (stock in)</option>
                <option value="consumption">Issue / consumption (stock out)</option>
                <option value="count">Stock count (set stock)</option>
              </select>
            </Field>
            <Field label="Item" error={fe.item}>
              <select value={f.item} onChange={set("item")} required>
                <option value="">Choose…</option>
                {(items.data || []).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
              </select>
            </Field>
            <Field label={f.kind === "count" ? "Counted quantity" : "Quantity"} error={fe.quantity}
              hint={selected ? `In stock: ${fmt(selected.stock, 1)} ${selected.unit}` : undefined}>
              <input type="number" min="0" step="0.01" value={f.quantity} onChange={set("quantity")} required />
            </Field>
            {f.kind === "purchase" && (
              <>
                <Field label="Unit cost" error={fe.unit_cost}><input type="number" min="0" step="0.01" value={f.unit_cost} onChange={set("unit_cost")} required /></Field>
                <Field label="Supplier" error={fe.supplier}>
                  <select value={f.supplier} onChange={set("supplier")}>
                    <option value="">—</option>
                    {(sups.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </Field>
              </>
            )}
            {f.kind !== "count" && (
              <Field label="Department" error={fe.department}>
                <select value={f.department} onChange={set("department")}>
                  <option value="">—</option>
                  {(depts.data || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </Field>
            )}
            <Field label="Date" error={fe.date}><input type="date" value={f.date} max={today()} onChange={set("date")} /></Field>
            <Field label="Note / bill no." error={fe.note}><input value={f.note} onChange={set("note")} /></Field>
            <div className="entry-actions">
              {f.kind === "purchase" && f.quantity && f.unit_cost && <span className="muted">Total {money(Number(f.quantity) * Number(f.unit_cost), cur)}</span>}
              {editing && <button type="button" className="btn ghost" onClick={() => { setEditing(null); setF(empty); setErr(null); }}>Cancel</button>}
              <button className="btn primary">{editing ? "Save changes" : "Record"}</button>
            </div>
          </form>
          {err && !Object.keys(fe).length && <ErrorBox error={err} />}
        </Card>
      )}
      <Card title="Recent movements" actions={
        <Tabs tabs={[{ key: "", label: "All" }, { key: "purchase", label: "Purchases" }, { key: "consumption", label: "Issues" }, { key: "count", label: "Counts" }]}
          value={filter} onChange={setFilter} />}>
        {list.loading && !list.data && <Loading />}
        <ErrorBox error={list.error} onRetry={list.reload} />
        {list.data && (list.data.length === 0 ? <Empty title="No movements yet" /> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Date</th><th>Type</th><th>Item</th><th className="num">Qty</th><th className="num">Unit cost</th><th className="num">Total</th><th>Supplier / dept.</th><th>Note</th><th /></tr></thead>
              <tbody>
                {list.data.map((t) => (
                  <tr key={t.id}>
                    <td>{shortDate(t.date)}</td>
                    <td><Badge tone={KIND_TONE[t.kind]}>{KIND_LABEL[t.kind]}</Badge></td>
                    <td>{t.item_name}</td>
                    <td className="num">{fmt(t.quantity, 2)} {t.unit}</td>
                    <td className="num">{t.unit_cost ? money(t.unit_cost, cur, 2) : "—"}</td>
                    <td className="num">{t.total_cost ? money(t.total_cost, cur) : "—"}</td>
                    <td>{t.supplier_name || t.department_name || "—"}</td>
                    <td className="muted small">{t.note}</td>
                    <td className="num nowrap">{canEdit && <>
                      <button className="btn ghost sm" onClick={() => edit(t)}>Edit</button>
                      <button className="btn ghost sm danger" onClick={() => remove(t)}>Delete</button>
                    </>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </Card>
    </>
  );
}
