import { useEffect, useState } from "react";
import { api } from "../api.js";
import { LineChart } from "../components/Charts.jsx";
import Icon from "../components/icons.jsx";
import { Badge, Card, Empty, ErrorBox, Kpi, Loading, PageHeader, useApi } from "../components/ui.jsx";
import { money, shortDate } from "../format.js";

const TREND = { rising: ["rising", "danger", "up"], falling: ["falling", "good", "down"], stable: ["stable", "neutral", null], unknown: ["unknown", "neutral", null] };
const DEMAND = { high: ["high demand", "info"], normal: ["normal demand", "neutral"], low: ["low demand", "warn"], unknown: ["demand unknown", "neutral"] };

function timeAgo(iso) {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  const d = Math.round(s / 86400);
  return `${d} day${d === 1 ? "" : "s"} ago`;
}

export default function Market({ user, notify, params, go }) {
  const { data, error, loading, reload } = useApi("/market/");
  const [selected, setSelected] = useState(params.item ? String(params.item) : null);
  const cur = user.organization.currency;
  useEffect(() => {
    if (!selected && data?.items?.length) setSelected(String(data.items[0].item_id));
  }, [data, selected]);
  useEffect(() => {
    // refresh quietly while the agent may be working
    const t = setInterval(() => reload(), 60000);
    return () => clearInterval(t);
  }, [reload]);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const cfg = data.config;
  const row = data.items.find((r) => String(r.item_id) === String(selected));
  const isAdmin = user.permissions.includes("team");
  const updateNow = async () => {
    try {
      const res = await api("/market/run/", { method: "POST" });
      notify(res.detail);
      reload();
    } catch (e) {
      notify(e.message, "danger");
    }
  };
  const t = data.tcb;

  return (
    <>
      <PageHeader title="Market watch" subtitle="Free Dhaka market prices from TCB (Trading Corporation of Bangladesh), checked automatically. New items are matched right away and prices update with every new TCB report, with no input from you.">
        {user.permissions.includes("decide") && <button className="btn ghost" onClick={updateNow}><Icon name="refresh" size={16} /> Update from TCB now</button>}
      </PageHeader>
      <Card>
        <div className="setup-box">
          <Icon name="search" size={26} />
          <div>
            <strong>{t.report_date ? `TCB report of ${shortDate(t.report_date)}` : "Waiting for the first TCB report"}</strong>
            <p className="muted small">
              {t.report_date ? `${t.products.length} commodities · loaded ${timeAgo(t.fetched_at)} · ` : ""}
              TCB covers essentials (rice, flour, oil, lentils, sugar, eggs, onions, spices, meat). Other items show “not in TCB list”.
              {cfg.configured ? " Items TCB does not cover are researched by the optional AI web search." : ""}
            </p>
            {t.error && <p className="small text-danger">Last download problem: {t.error}</p>}
          </div>
          {t.file_url && <a className="btn ghost sm" href={t.file_url} target="_blank" rel="noopener noreferrer">Open TCB report</a>}
        </div>
      </Card>
      <div className="kpis">
        <Kpi label="Covered by TCB" value={`${data.summary.covered} of ${data.summary.watched}`} hint={`${data.summary.checked} items have market prices`} icon="search" />
        <Kpi label="Market rising" value={data.summary.rising} tone={data.summary.rising ? "danger" : ""} hint="buy before suppliers raise prices" icon="up" />
        <Kpi label="Market falling" value={data.summary.falling} tone={data.summary.falling ? "good" : ""} hint="good time to negotiate" icon="down" />
        <Kpi label="Need attention" value={data.summary.attention} tone={data.summary.attention ? "warn" : ""} hint="overpaying or priced above market" icon="alert" />
      </div>
      {cfg.worker_running === false && <p className="muted small">The agent starts with the server (start.bat).</p>}
      <div className="split">
        <Card className="item-list" pad={false}>
          <ul>
            {data.items.map((r) => (
              <li key={r.item_id} className={String(r.item_id) === String(selected) ? "active" : ""} onClick={() => setSelected(String(r.item_id))}>
                <div className="li-main">
                  <strong>{r.item}</strong>
                  <span className="muted small">
                    {!r.watch ? "not watched" : r.latest ? `${money(r.latest.price_typical, cur)} market · ${timeAgo(r.latest.checked_at)}` : r.source ? "waiting for first check" : "not in TCB list"}
                  </span>
                </div>
                <div className="li-side">
                  {r.latest && TREND[r.latest.price_trend][2] && <Badge tone={TREND[r.latest.price_trend][1]}><Icon name={TREND[r.latest.price_trend][2]} size={11} /></Badge>}
                  {r.latest?.comparisons?.some((c) => c.severity !== "low") && <Badge tone="warn">!</Badge>}
                </div>
              </li>
            ))}
          </ul>
        </Card>
        {row ? <ItemMarket key={row.item_id} row={row} cur={cur} user={user} notify={notify} onChanged={reload} go={go} products={t.products} /> : <Card><Empty title="No items yet" /></Card>}
      </div>
    </>
  );
}

function ItemMarket({ row, cur, user, notify, onChanged, go, products }) {
  const hist = useApi(`/market/${row.item_id}/`, [row.item_id]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const s = row.latest;
  const canRun = user.permissions.includes("decide");
  const runNow = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api(`/market/${row.item_id}/`, { method: "POST" });
      notify(`Market price for ${row.item} updated.`);
      hist.reload();
      onChanged();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };
  const okHist = (hist.data || []).filter((h) => h.status === "ok" && h.price_typical).reverse();
  const tcbPoints = s?.history_points || [];
  return (
    <div className="stack">
      <Card title={row.item} subtitle={s ? `Updated ${shortDate(s.checked_at)} (${timeAgo(s.checked_at)}) · next update ${row.source === "tcb" ? "with the next TCB report" : row.next_check ? shortDate(row.next_check) : "—"}` : "No market price yet"}
        actions={canRun && row.source && <button className="btn primary sm" disabled={busy} onClick={runNow}>{busy ? "Updating…" : <><Icon name="refresh" size={14} /> Update now</>}</button>}>
        <ErrorBox error={err} />
        {row.last_error && <div className="error-box" style={{ marginBottom: 12 }}><span>Last check failed: {row.last_error}</span></div>}
        {!s ? <Empty title={row.source ? "No market price yet" : "Not in the TCB price list"}>{!row.watch ? "Market watch is off for this item (Inventory → Edit)." : row.source ? "The agent fills this in automatically within a few minutes." : "TCB covers essentials only. If this item is sold under a TCB commodity, choose it below."}</Empty> : (
          <>
            <div className="chips">
              <Badge tone="info">{s.source === "tcb" ? `TCB · ${shortDate(s.report_date)}` : "AI web search"}</Badge>
              <Badge tone={TREND[s.price_trend][1]}>price {TREND[s.price_trend][0]}</Badge>
              {s.source !== "tcb" && <Badge tone={DEMAND[s.demand_signal][1]}>{DEMAND[s.demand_signal][0]}</Badge>}
              <Badge tone={s.confidence === "high" ? "good" : s.confidence === "medium" ? "info" : "warn"}>{s.confidence} confidence</Badge>
              {s.product_matched && <span className="muted small">Matched: {s.product_matched}{s.unit && s.source !== "tcb" ? ` · per ${s.unit}` : ""}</span>}
            </div>
            <div className="market-prices">
              <div><span className="muted small">Market low (Dhaka)</span><strong>{money(s.price_low, cur, 2)}</strong></div>
              <div className="typical"><span className="muted small">Typical market price</span><strong>{money(s.price_typical, cur, 2)}</strong></div>
              <div><span className="muted small">Market high</span><strong>{money(s.price_high, cur, 2)}</strong></div>
              <div><span className="muted small">Your supplier price</span><strong>{s.context?.our_cost ? money(s.context.our_cost, cur, 2) : "—"}</strong></div>
              <div><span className="muted small">Your selling price</span><strong>{s.context?.our_price ? money(s.context.our_price, cur, 2) : "—"}</strong></div>
            </div>
            <PriceBar s={s} cur={cur} />
            {s.summary && <p className="explain">{s.summary}</p>}
            {s.comparisons?.length > 0 && (
              <ul className="pop-list">{s.comparisons.map((c) => (
                <li key={c.kind}><div className="row-between"><span>{c.text}</span><Badge tone={c.severity === "high" ? "danger" : c.severity === "medium" ? "warn" : "info"}>{c.severity}</Badge></div></li>
              ))}</ul>
            )}
            <dl className="dl wide market-notes">
              {s.trend_note && <><dt>Price trend</dt><dd>{s.trend_note}</dd></>}
              {s.demand_note && <><dt>Demand</dt><dd>{s.demand_note}</dd></>}
              {s.outlook && <><dt>Outlook</dt><dd>{s.outlook}</dd></>}
            </dl>
            <div className="form-actions" style={{ justifyContent: "flex-start" }}>
              <button className="btn ghost sm" onClick={() => go("forecast", { item: row.item_id })}>See our own forecast</button>
            </div>
          </>
        )}
      </Card>
      {tcbPoints.length >= 2 && (
        <Card title="Price movement (TCB)" subtitle="Dhaka market price a year, a month and a week ago, and today, for your unit">
          <LineChart labels={tcbPoints.map((p) => p.label)} yFormat={(v) => money(v, cur)}
            series={[{ name: "Typical market price", values: tcbPoints.map((p) => p.typical), color: "var(--c1)", dots: true }]}
            band={{ lower: tcbPoints.map((p) => p.low), upper: tcbPoints.map((p) => p.high), label: "market range" }} />
        </Card>
      )}
      <TcbMatch row={row} products={products} user={user} notify={notify} onChanged={() => { onChanged(); hist.reload(); }} />
      {okHist.length >= 3 && (
        <Card title="Market price history" subtitle="Typical market price at each update">
          <LineChart labels={okHist.map((h) => shortDate(h.checked_at))} yFormat={(v) => money(v, cur)}
            series={[{ name: "Typical market price", values: okHist.map((h) => h.price_typical), color: "var(--c1)", dots: true }]}
            band={{ lower: okHist.map((h) => h.price_low), upper: okHist.map((h) => h.price_high), label: "market range" }} />
        </Card>
      )}
      {s && (
        <Card title="Source" subtitle={s.queries?.length ? `Searched: ${s.queries.join(" · ")}` : undefined}>
          {s.sources?.length ? (
            <ul className="source-list">{s.sources.map((src) => (
              <li key={src.url}><a href={src.url} target="_blank" rel="noopener noreferrer">{src.title}</a>
                <span className="muted small"> {new URL(src.url).hostname}{src.page_age ? ` · ${src.page_age}` : ""}{src.cited ? " · cited" : ""}</span></li>
            ))}</ul>
          ) : <p className="muted">No sources were returned.</p>}
          <p className="muted small">{s.source === "tcb" ? "Official TCB retail prices for Dhaka city. Your area and wholesale prices may differ." : "Findings come from public web pages and may be incomplete. Check the sources before big decisions."}</p>
        </Card>
      )}
    </div>
  );
}

function PriceBar({ s, cur }) {
  const pts = [s.price_low, s.price_high, s.context?.our_cost, s.context?.our_price].filter((v) => v);
  if (!s.price_low || !s.price_high || pts.length < 2) return null;
  const min = Math.min(...pts) * 0.95;
  const max = Math.max(...pts) * 1.05;
  const pos = (v) => `${((v - min) / (max - min)) * 100}%`;
  return (
    <div className="price-bar" aria-label="Your prices compared with the market range">
      <div className="pb-track" />
      <div className="pb-range" style={{ left: pos(s.price_low), width: `calc(${pos(s.price_high)} - ${pos(s.price_low)})` }} />
      {s.context?.our_cost && <div className="pb-mark cost" style={{ left: pos(s.context.our_cost) }}><span>you buy {money(s.context.our_cost, cur)}</span></div>}
      {s.context?.our_price && <div className="pb-mark sell" style={{ left: pos(s.context.our_price) }}><span>you sell {money(s.context.our_price, cur)}</span></div>}
    </div>
  );
}

function TcbMatch({ row, products, user, notify, onChanged }) {
  const canEdit = user.permissions.includes("inventory_edit");
  const [open, setOpen] = useState(false);
  const [choice, setChoice] = useState(row.tcb_choice.product || row.tcb?.name || "");
  const [factor, setFactor] = useState(row.tcb_choice.factor ?? row.tcb?.factor ?? 1);
  const [busy, setBusy] = useState(false);
  if (!products?.length) return null;
  const save = async (clear) => {
    setBusy(true);
    try {
      await api(`/items/${row.item_id}/`, { method: "PATCH", body: clear ? { tcb_product: "", tcb_factor: null } : { tcb_product: choice, tcb_factor: Number(factor) || 1 } });
      await api(`/market/${row.item_id}/`, { method: "POST" }).catch(() => null);
      notify(clear ? "Back to automatic matching." : "TCB match saved and price updated.");
      setOpen(false);
      onChanged();
    } catch (e) {
      notify(e.message, "danger");
    } finally {
      setBusy(false);
    }
  };
  const sel = products.find((p) => p.name === choice);
  return (
    <Card title="TCB match" subtitle="Which TCB commodity this item is compared with, and how units convert"
      actions={canEdit && !open && <button className="btn ghost sm" onClick={() => setOpen(true)}>{row.tcb ? "Change" : "Choose a TCB commodity"}</button>}>
      {row.tcb ? (
        <p>Compared with <b>{row.tcb.name}</b> ({row.tcb.unit}) {row.tcb.factor !== 1 && <>× <b>{row.tcb.factor}</b> per {row.unit}</>}
          {" "}<Badge tone={row.tcb.manual ? "info" : "neutral"}>{row.tcb.manual ? "your choice" : "matched automatically"}</Badge>
          <br /><span className="muted small">{row.tcb.note}</span></p>
      ) : <p className="muted">Not matched. TCB does not list this kind of product.</p>}
      {open && (
        <div className="stack" style={{ marginTop: 12 }}>
          <div className="form-row">
            <label className="field"><span className="field-label">TCB commodity</span>
              <select value={choice} onChange={(e) => setChoice(e.target.value)}>
                <option value="">Choose…</option>
                {products.map((p) => <option key={p.name + p.unit} value={p.name}>{p.name} · {p.unit}{p.today ? ` · ${p.today[0]}–${p.today[1]}` : ""}</option>)}
              </select>
            </label>
            <label className="field" style={{ maxWidth: 220 }}><span className="field-label">TCB units in one {row.unit}</span>
              <input type="number" min="0.001" step="any" value={factor} onChange={(e) => setFactor(e.target.value)} />
            </label>
          </div>
          {sel && <p className="muted small">Example: if TCB prices {sel.unit} and your {row.unit} holds 3 of those, enter 3. A dozen eggs = 3 হালি; a 5 kg bag = 5 কেজি.</p>}
          <div className="form-actions">
            {row.tcb_choice.product && <button className="btn ghost" disabled={busy} onClick={() => save(true)}>Use automatic match</button>}
            <button className="btn ghost" onClick={() => setOpen(false)}>Cancel</button>
            <button className="btn primary" disabled={busy || !choice} onClick={() => save(false)}>Save</button>
          </div>
        </div>
      )}
    </Card>
  );
}
