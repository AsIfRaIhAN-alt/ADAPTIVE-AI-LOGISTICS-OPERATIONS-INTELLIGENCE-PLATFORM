import { useState } from "react";
import { api, download } from "../api.js";
import Icon from "../components/icons.jsx";
import { Card, ErrorBox, Field, PageHeader } from "../components/ui.jsx";

const IMPORTS = [
  { key: "items", label: "Items", note: "Existing items with the same name are updated." },
  { key: "suppliers", label: "Suppliers", note: "Existing suppliers with the same name are updated." },
  { key: "prices", label: "Supplier prices", note: "New supplier names are created automatically; delivery_days is optional." },
  { key: "transactions", label: "Purchases, issues and counts", note: "kind = purchase, consumption or count. Items must exist first." },
  { key: "customers", label: "Customers", note: "Existing customers with the same name are updated." },
  { key: "sales", label: "Sales (invoice lines)", note: "One row per line; rows with the same invoice_number form one invoice." },
];

const EXPORTS = [
  ["items", "Items with current stock"], ["transactions", "Purchases, issues and counts"], ["sales", "Sales lines"],
  ["customers", "Customers"], ["suppliers", "Suppliers"], ["prices", "Supplier prices"],
  ["recommendations", "Purchase plan"], ["forecasts", "Demand & price forecasts"], ["rfm", "RFM scores"],
];

export default function DataIO({ notify }) {
  const [kind, setKind] = useState("items");
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const spec = IMPORTS.find((i) => i.key === kind);

  const send = async (commit) => {
    if (!file) return;
    setBusy(true);
    setErr(null);
    const form = new FormData();
    form.append("file", file);
    form.append("commit", commit ? "true" : "false");
    try {
      const res = await api(`/import/${kind}/`, { method: "POST", form });
      setResult(res);
      if (commit) {
        notify(`Imported ${res.saved} ${kind}.`);
        setFile(null);
      }
    } catch (ex) {
      if (ex.fields?.errors) setResult(ex.fields);
      else setErr(ex);
    } finally {
      setBusy(false);
    }
  };

  const cols = result?.preview?.length ? Object.keys(result.preview[0]) : [];
  return (
    <>
      <PageHeader title="Import & export" subtitle="Bring in historical records from spreadsheets or ERP exports (CSV, UTF-8, Bangla supported) and export any data for Excel." />
      <div className="grid-2-1">
        <Card title="Import CSV" subtitle="All rows are checked first. If any row has a problem, nothing is saved.">
          <div className="form-row">
            <Field label="Data type">
              <select value={kind} onChange={(e) => { setKind(e.target.value); setResult(null); }}>
                {IMPORTS.map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
              </select>
            </Field>
            <button className="btn ghost align-end" onClick={() => download(`/import/${kind}/template/`, `${kind}_template.csv`)}>
              <Icon name="download" size={15} /> Template
            </button>
          </div>
          <p className="muted small">{spec.note}</p>
          <label className="file-drop">
            <input type="file" accept=".csv,text/csv" onChange={(e) => { setFile(e.target.files[0] || null); setResult(null); }} />
            <Icon name="upload" size={22} />
            <span>{file ? file.name : "Choose a CSV file"}</span>
          </label>
          <div className="form-actions">
            <button className="btn ghost" disabled={!file || busy} onClick={() => send(false)}>Check & preview</button>
            <button className="btn primary" disabled={!file || busy || !result || result.errors?.length > 0 || result.saved > 0} onClick={() => send(true)}>
              {busy ? "Working…" : `Import ${result?.rows ?? ""} rows`}
            </button>
          </div>
          <ErrorBox error={err} />
          {result && (
            <div className="import-result">
              {result.saved > 0 ? <p className="text-good"><strong>Saved {result.saved} records.</strong></p>
                : result.errors?.length ? <p className="text-danger"><strong>{result.error_count || result.errors.length} problem(s) found. Nothing was saved.</strong></p>
                  : <p><strong>{result.rows} rows are valid.</strong> Check the preview, then import.</p>}
              {result.errors?.length > 0 && (
                <table className="table compact">
                  <thead><tr><th className="num">Row</th><th>Problem</th></tr></thead>
                  <tbody>{result.errors.map((e, i) => <tr key={i}><td className="num">{e.row}</td><td>{e.message}</td></tr>)}</tbody>
                </table>
              )}
              {!result.errors?.length && cols.length > 0 && !result.saved && (
                <div className="table-wrap">
                  <table className="table compact">
                    <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                    <tbody>{result.preview.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{r[c] === null ? "" : String(r[c])}</td>)}</tr>)}</tbody>
                  </table>
                  <p className="muted small">Showing the first {result.preview.length} of {result.rows} rows.</p>
                </div>
              )}
            </div>
          )}
        </Card>
        <Card title="Export CSV" subtitle="Opens in Excel; Bangla text is preserved.">
          <div className="export-list">
            {EXPORTS.map(([k, label]) => (
              <button key={k} className="btn ghost block left" onClick={() => download(`/export/${k}/`, `${k}.csv`).catch((e) => notify(e.message, "danger"))}>
                <Icon name="download" size={15} /> {label}
              </button>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
