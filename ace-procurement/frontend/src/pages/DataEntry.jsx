import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api.js";
import Icon from "../icons.jsx";
import { useLanguage, useT } from "../i18n.js";

const today = () => new Date().toISOString().slice(0, 10);
const KINDS = { purchase: "Purchase", consumption: "Consumption", inventory_count: "Inventory count" };
const PAGE_SIZE = 25;

function displayDate(value, language) {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat(language === "bn" ? "bn-BD" : "en", { day: "numeric", month: "short", year: "numeric" })
    .format(new Date(year, month - 1, day));
}

function displayPrice(value, language) {
  return value === null || value === undefined
    ? "—"
    : `৳${Number(value).toLocaleString(language === "bn" ? "bn-BD" : "en-BD", { maximumFractionDigits: 2 })}`;
}

function InventoryFormHeader({ icon, tone, title }) {
  return (
    <div className="inventory-form-head">
      <span className={`inventory-form-icon ${tone}`}><Icon name={icon} size={18} /></span>
      <h3>{title}</h3>
    </div>
  );
}

function useForm(initial) {
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState({});
  const [note, setNote] = useState("");
  return { values, setValues, errors, setErrors, note, setNote,
           bind: (k) => ({ value: values[k], onChange: (e) => setValues({ ...values, [k]: e.target.value }) }) };
}

function showErrors(form, err, t) {
  if (err instanceof ApiError) {
    const fe = {};
    for (const [k, v] of Object.entries(err.fields)) fe[k] = t(Array.isArray(v) ? v.join(" ") : String(v));
    form.setErrors(fe);
    form.setNote(Object.keys(fe).length ? "" : t(err.message));
  } else form.setNote(t("Unexpected error."));
}

// section: "inventory" (items, suppliers, prices, stock) | "transactions" (record form + records).
// query: text from the top-bar search box.
export default function DataEntry({
  section = "all", query = "", transactionDraft = null, onDraftConsumed, canEdit = true,
}) {
  const t = useT();
  const language = useLanguage();
  const showInventory = section !== "transactions";
  const showTransactions = section !== "inventory";
  const q = query.trim().toLowerCase();
  const [items, setItems] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [txs, setTxs] = useState([]);
  const [filter, setFilter] = useState("");
  const [recordsPage, setRecordsPage] = useState(1);

  const reload = useCallback(async () => {
    const [i, s, t] = await Promise.all([
      api("/items/"), api("/suppliers/"), api(`/transactions/${filter ? `?item=${filter}` : ""}`),
    ]);
    setItems(i); setSuppliers(s); setTxs(t);
  }, [filter]);
  useEffect(() => { reload().catch(() => {}); }, [reload]);
  useEffect(() => { setRecordsPage(1); }, [filter, q]);

  // ---- forms -------------------------------------------------------------
  const itemForm = useForm({ name: "", unit: "pcs" });
  const supForm = useForm({ name: "", delivery_days: 3 });
  const priceForm = useForm({ item: "", supplier: "", unit_price: "", recorded_on: today() });
  const txForm = useForm({
    item: transactionDraft ? String(transactionDraft.itemId) : "",
    kind: transactionDraft?.kind || "purchase",
    quantity: transactionDraft?.quantity === undefined ? "" : String(transactionDraft.quantity),
    unit_price: transactionDraft?.unitPrice === undefined ? "" : String(transactionDraft.unitPrice),
    supplier: transactionDraft?.supplierId ? String(transactionDraft.supplierId) : "",
    department: "",
    date: today(),
  });

  useEffect(() => {
    if (transactionDraft) onDraftConsumed?.();
  }, [transactionDraft, onDraftConsumed]);

  async function submit(form, path, body, after) {
    form.setErrors({}); form.setNote("");
    try {
      await api(path, { method: "POST", body });
      form.setNote("Saved.");
      after?.();
      await reload();
    } catch (err) { showErrors(form, err, t); }
  }

  const addItem = (e) => { e.preventDefault();
    if (!itemForm.values.name.trim()) return itemForm.setErrors({ name: "Required." });
    submit(itemForm, "/items/", itemForm.values, () => itemForm.setValues({ name: "", unit: "pcs" })); };

  const addSupplier = (e) => { e.preventDefault();
    if (!supForm.values.name.trim()) return supForm.setErrors({ name: "Required." });
    submit(supForm, "/suppliers/", { ...supForm.values, delivery_days: Number(supForm.values.delivery_days) },
      () => supForm.setValues({ name: "", delivery_days: 3 })); };

  const addPrice = (e) => { e.preventDefault();
    const v = priceForm.values; const errs = {};
    if (!v.item) errs.item = "Choose an item.";
    if (!v.supplier) errs.supplier = "Choose a supplier.";
    if (!(Number(v.unit_price) > 0)) errs.unit_price = "Enter a price above 0.";
    if (Object.keys(errs).length) return priceForm.setErrors(errs);
    submit(priceForm, "/prices/", { ...v, item: Number(v.item), supplier: Number(v.supplier) });
  };

  const addTx = (e) => { e.preventDefault();
    const v = txForm.values; const errs = {};
    const isCount = v.kind === "inventory_count";
    if (!v.item) errs.item = "Choose an item.";
    const q = Number(v.quantity);
    if (v.quantity === "" || !Number.isInteger(q) || q < (isCount ? 0 : 1)) errs.quantity = isCount ? "Whole number, 0 or more." : "Whole number, 1 or more.";
    if (v.kind === "purchase" && !(Number(v.unit_price) > 0)) errs.unit_price = "Price required for a purchase.";
    if (!v.date) errs.date = "Required.";
    if (Object.keys(errs).length) return txForm.setErrors(errs);
    submit(txForm, "/transactions/", {
      item: Number(v.item), kind: v.kind, quantity: q, date: v.date, department: v.department,
      unit_price: v.kind === "purchase" ? v.unit_price : null,
      supplier: v.kind === "purchase" && v.supplier ? Number(v.supplier) : null,
    }, () => txForm.setValues({ ...v, quantity: "", unit_price: "" }));
  };

  async function editQty(transaction) {
    const input = window.prompt(`${t("New quantity for")} ${transaction.item_name} (${t(KINDS[transaction.kind])}, ${transaction.date}):`, transaction.quantity);
    if (input === null) return;
    try {
      await api(`/transactions/${transaction.id}/`, { method: "PATCH", body: { quantity: Number(input) } });
      await reload();
    } catch (err) { window.alert(t(err.message)); }
  }
  async function remove(transaction) {
    if (!window.confirm(t("Delete this record?"))) return;
    try { await api(`/transactions/${transaction.id}/`, { method: "DELETE" }); await reload(); }
    catch (err) { window.alert(t(err.message)); }
  }

  const Err = ({ f, k }) => (f.errors[k] ? <span className="err">{f.errors[k]}</span> : null);
  const Note = ({ f }) => (f.note ? <p className={f.note === "Saved." ? "ok" : "err box"}>{t(f.note)}</p> : null);
  const visibleItems = items.filter((item) => !q || item.name.toLowerCase().includes(q));
  const filteredTransactions = txs.filter((transaction) =>
    !q || [transaction.item_name, transaction.supplier_name, transaction.department, KINDS[transaction.kind]]
      .some((value) => (value || "").toLowerCase().includes(q))
  );
  const pageCount = Math.max(1, Math.ceil(filteredTransactions.length / PAGE_SIZE));
  const pageStart = (recordsPage - 1) * PAGE_SIZE;
  const visibleTransactions = filteredTransactions.slice(pageStart, pageStart + PAGE_SIZE);
  const itemById = new Map(items.map((item) => [item.id, item]));
  useEffect(() => {
    setRecordsPage((current) => Math.min(current, pageCount));
  }, [pageCount]);

  return (
    <div>
      {showInventory && canEdit && <div className="grid inventory-input-grid">
        <form className="card inventory-form-card item-entry-card" onSubmit={addItem} noValidate>
          <InventoryFormHeader icon="box" tone="catalog" title={t("Add item")} />
          <div className="inventory-form-fields item-fields">
            <label>{t("Name")}<input placeholder="A4 Paper Ream" {...itemForm.bind("name")} />
              <Err f={itemForm} k="name" /></label>
            <label>{t("Unit")}<input placeholder="pcs" {...itemForm.bind("unit")} /></label>
          </div>
          <button className="primary inventory-submit"><span>{t("Add item")}</span><i aria-hidden="true">→</i></button>
          <Note f={itemForm} />
        </form>

        <form className="card inventory-form-card supplier-entry-card" onSubmit={addSupplier} noValidate>
          <InventoryFormHeader icon="cart" tone="suppliers" title={t("Add supplier")} />
          <div className="inventory-form-fields supplier-fields">
            <label>{t("Name")}<input placeholder={t("Supplier name")} {...supForm.bind("name")} />
              <Err f={supForm} k="name" /></label>
            <label>{t("Lead time (days)")}<input type="number" min="0" {...supForm.bind("delivery_days")} /></label>
          </div>
          <button className="primary inventory-submit"><span>{t("Add supplier")}</span><i aria-hidden="true">→</i></button>
          <Note f={supForm} />
        </form>

        <form className="card inventory-form-card price-entry-card" onSubmit={addPrice} noValidate>
          <InventoryFormHeader icon="card" tone="price-book" title={t("Supplier price")} />
          <div className="inventory-form-fields price-fields">
            <label>{t("Item")}<select {...priceForm.bind("item")}><option value="">{t("Choose item")}</option>
              {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
              <Err f={priceForm} k="item" /></label>
            <label>{t("Supplier")}<select {...priceForm.bind("supplier")}><option value="">{t("Choose supplier")}</option>
              {suppliers.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select>
              <Err f={priceForm} k="supplier" /></label>
            <label>{t("Unit price")}<input type="number" min="0.01" step="0.01" placeholder="0.00" {...priceForm.bind("unit_price")} />
              <Err f={priceForm} k="unit_price" /></label>
            <label>{t("Date")}<input type="date" max={today()} {...priceForm.bind("recorded_on")} /></label>
          </div>
          <button className="primary inventory-submit"><span>{t("Save supplier price")}</span><i aria-hidden="true">→</i></button>
          <Note f={priceForm} />
        </form>
      </div>}

      {showTransactions && canEdit && <form className="card transaction-entry-card" onSubmit={addTx} noValidate>
        <div className="entry-form-heading">
          <span className="entry-form-icon" aria-hidden="true"><Icon name="card" size={18} /></span>
          <h3>{t("Record transaction")}</h3>
        </div>
        <div className="row">
          <label>{t("Type")}<select {...txForm.bind("kind")}>
            {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}</select></label>
          <label>{t("Item")}<select {...txForm.bind("item")}><option value="">{t("Select…")}</option>
            {items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select><Err f={txForm} k="item" /></label>
          <label>{t("Quantity")}<input type="number" min="0" {...txForm.bind("quantity")} /><Err f={txForm} k="quantity" /></label>
          {txForm.values.kind === "purchase" && (<>
            <label>{t("Unit price")}<input type="number" step="0.01" {...txForm.bind("unit_price")} /><Err f={txForm} k="unit_price" /></label>
            <label>{t("Supplier")}<select {...txForm.bind("supplier")}><option value="">—</option>
              {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
          </>)}
          {txForm.values.kind === "consumption" && (
            <label>{t("Department")}<input {...txForm.bind("department")} /></label>)}
          <label>{t("Date")}<input type="date" max={today()} {...txForm.bind("date")} /><Err f={txForm} k="date" /></label>
        </div>
        <button className="primary">{t("Save record")}</button><Note f={txForm} />
      </form>}

      {showInventory && <section className="card records-card inventory-records-card">
        <div className="records-card-head">
          <div className="records-heading">
            <span className="records-heading-icon inventory"><span /></span>
            <div><h3>{t("Current inventory")}</h3><p className="muted">{t("Items and recorded on-hand quantities")}</p></div>
          </div>
          <span className="records-count">{visibleItems.length} {t(visibleItems.length === 1 ? "item" : "items")}</span>
        </div>
        <div className="table-scroll">
          <table className="record-table inventory-table">
            <thead><tr><th>{t("Item")}</th><th>{t("Unit")}</th><th className="num">{t("Current stock")}</th><th>{t("Availability")}</th></tr></thead>
            <tbody>
              {visibleItems.map((item) => {
                const stock = Number(item.current_stock);
                return (
                  <tr key={item.id}>
                    <td>
                      <div className="record-item">
                        <span className={`item-avatar item-color-${item.id % 5}`}>{item.name.trim().charAt(0).toUpperCase()}</span>
                        <span><strong>{item.name}</strong><small>{t("Item")} #{item.id}</small></span>
                      </div>
                    </td>
                    <td><span className="unit-tag">{item.unit}</span></td>
                    <td className="num"><strong className={`stock-number ${stock > 0 ? "available" : "empty"}`}>
                      {stock.toLocaleString("en-BD")}
                    </strong></td>
                    <td><span className={`stock-status ${stock > 0 ? "available" : "empty"}`}>
                      <i />{t(stock > 0 ? "In stock" : "Out of stock")}
                    </span></td>
                  </tr>
                );
              })}
              {!visibleItems.length && <tr><td colSpan="4" className="record-empty">
                {t(items.length ? "No inventory items match your search." : "No inventory items have been added yet.")}
              </td></tr>}
            </tbody>
          </table>
        </div>
        {suppliers.length > 0 && <p className="supplier-footnote">
          <strong>{suppliers.length}</strong> {t("suppliers available")}
          <span>{suppliers.map((supplier) => `${supplier.name} · ${supplier.delivery_days}d`).join("  /  ")}</span>
        </p>}
      </section>}

      {showTransactions && <section className="card records-card transactions-records-card">
        <div className="records-card-head transaction-card-head">
          <div className="records-heading">
            <span className="records-heading-icon transactions"><span /></span>
            <div><h3>{t("All transactions")}</h3><p className="muted">{t("Purchases, consumption, and inventory counts")}</p></div>
          </div>
          <div className="records-head-tools">
            <label className="records-filter">{t("Filter item")}
              <select aria-label={t("Filter transactions by item")} value={filter} onChange={(event) => setFilter(event.target.value)}>
                <option value="">{t("All items")}</option>{items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </label>
            <span className="records-count">{filteredTransactions.length.toLocaleString(language === "bn" ? "bn-BD" : "en-BD")} {t("records")}</span>
          </div>
        </div>
        <div className="table-scroll">
          <table className="record-table transaction-table">
            <thead><tr><th>{t("Date")}</th><th>{t("Item")}</th><th>{t("Movement")}</th><th className="num">{t("Quantity")}</th>
              <th className="num">{t("Unit price")}</th><th>{t("Supplier / department")}</th>{canEdit && <th>{t("Actions")}</th>}</tr></thead>
            <tbody>
              {visibleTransactions.map((transaction) => {
                const item = itemById.get(transaction.item);
                const sign = transaction.kind === "purchase" ? "+" : transaction.kind === "consumption" ? "-" : "";
                const source = transaction.kind === "purchase"
                  ? transaction.supplier_name || t("Supplier not selected")
                  : transaction.kind === "consumption" ? transaction.department || t("Department not set") : t("Physical count");
                return (
                  <tr className={`transaction-row ${transaction.kind}`} key={transaction.id}>
                    <td><time className="transaction-date" dateTime={transaction.date}>{displayDate(transaction.date, language)}</time></td>
                    <td>
                      <div className="record-item transaction-item">
                        <span className={`item-avatar item-color-${transaction.item % 5}`}>{transaction.item_name.trim().charAt(0).toUpperCase()}</span>
                        <span><strong>{transaction.item_name}</strong><small>{item?.unit || t("Item")} · #{transaction.item}</small></span>
                      </div>
                    </td>
                    <td><span className={`movement-tag ${transaction.kind}`}><i />{t(KINDS[transaction.kind])}</span></td>
                    <td className="num">
                      <strong className={`movement-quantity ${transaction.kind}`}>{sign}{Number(transaction.quantity).toLocaleString(language === "bn" ? "bn-BD" : "en-BD")}</strong>
                      <small className="quantity-unit">{item?.unit || t("units")}</small>
                    </td>
                    <td className="num"><span className="transaction-price">{displayPrice(transaction.unit_price, language)}</span></td>
                    <td><span className={`transaction-source ${transaction.kind}`}>{source}</span></td>
                    {canEdit && <td>
                      <div className="record-actions">
                        <button type="button" className="record-action edit" onClick={() => editQty(transaction)}>{t("Edit")}</button>
                        <button type="button" className="record-action delete" onClick={() => remove(transaction)}>{t("Delete")}</button>
                      </div>
                    </td>}
                  </tr>
                );
              })}
              {!filteredTransactions.length && <tr><td colSpan={canEdit ? 7 : 6} className="record-empty">
                {t(txs.length ? "No transactions match your search or item filter." : "No transaction records yet.")}
              </td></tr>}
            </tbody>
          </table>
        </div>
        <div className="records-pagination">
          <span>{t("Showing")} <strong>{filteredTransactions.length ? pageStart + 1 : 0}–{Math.min(pageStart + PAGE_SIZE, filteredTransactions.length)}</strong> {t("of")} <strong>{filteredTransactions.length.toLocaleString(language === "bn" ? "bn-BD" : "en-BD")}</strong> {t("records")}</span>
          <div className="pagination-controls">
            <button type="button" className="page-button" disabled={recordsPage <= 1}
                    onClick={() => setRecordsPage((current) => Math.max(1, current - 1))}>{t("Previous")}</button>
            <span>{t("Page")} <strong>{Math.min(recordsPage, pageCount)}</strong> {t("of")} {pageCount}</span>
            <button type="button" className="page-button" disabled={recordsPage >= pageCount}
                    onClick={() => setRecordsPage((current) => Math.min(pageCount, current + 1))}>{t("Next")}</button>
          </div>
        </div>
      </section>}
    </div>
  );
}
