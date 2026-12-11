import { useState } from "react";
import { download } from "../api.js";
import { Donut, HBars } from "../components/Charts.jsx";
import Icon from "../components/icons.jsx";
import { KpiPop, PopHead } from "../components/KpiPop.jsx";
import { Badge, Card, Empty, ErrorBox, Field, Kpi, Loading, PageHeader, Tabs, useApi } from "../components/ui.jsx";
import { compact, fmt, money, shortDate } from "../format.js";
import { SEG_TONE } from "./Customers.jsx";

const TREND = { better: ["↑", "good"], worse: ["↓", "danger"], same: ["→", "neutral"], new: ["new", "info"] };

export default function RFM({ user, notify }) {
  const { data, error, loading, reload } = useApi("/rfm/");
  const [segment, setSegment] = useState(null);
  const [view, setView] = useState("analysis");
  const cur = user.organization.currency;
  if (loading && !data) return <Loading label="Scoring customers…" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data.customers.length) {
    return (<><PageHeader title="RFM analysis" /><Card><Empty title="No customer sales yet">RFM needs invoices linked to named customers.</Empty></Card></>);
  }
  const rows = data.customers.filter((c) => !segment || c.segment === segment);
  const total = data.customers.length;
  const revenue = data.segments.reduce((a, s) => a + s.revenue, 0);
  const top = data.segments.filter((s) => ["Champions", "Loyal Customers"].includes(s.segment));
  const risk = data.segments.filter((s) => ["At Risk", "Can't Lose Them"].includes(s.segment));
  const colors = Object.fromEntries(data.segments.map((s) => [s.segment, s.color]));

  return (
    <>
      <PageHeader title="RFM customer segmentation"
        subtitle={`Each customer gets a 1–5 score for Recency (days since last purchase), Frequency (invoices) and Monetary value (total spent), relative to other customers. As of ${shortDate(data.as_of)}.`}>
        {user.permissions.includes("import_export") && <button className="btn ghost" onClick={() => download("/export/rfm/", "rfm.csv")}><Icon name="download" size={16} /> Export CSV</button>}
      </PageHeader>
      <Tabs tabs={[{ key: "analysis", label: "Segments" }, { key: "offers", label: "Personal offers" }]} value={view} onChange={setView} />
      {view === "offers" ? <Offers data={data} user={user} notify={notify} /> : (<>
      <div className="kpis">
        <KpiPop index={0} detail={<SegmentDetail segments={data.segments} onPick={setSegment} />}>
          <Kpi label="Customers scored" value={total} hint={`walk-in sales ${compact(data.walk_in_revenue, cur)} not included`} icon="users" />
        </KpiPop>
        <KpiPop index={1} detail={<CustomerListDetail title="Your best customers" sub="Champions and loyal customers, highest spend first"
          rows={data.customers.filter((c) => ["Champions", "Loyal Customers"].includes(c.segment))} cur={cur}
          action="Reward them: loyalty points, early access to new stock, thank-you offers." />}>
          <Kpi label="Champions + loyal" value={top.reduce((a, s) => a + s.customers, 0)}
            hint={`${fmt(top.reduce((a, s) => a + s.revenue, 0) / (revenue || 1) * 100)}% of customer revenue`} tone="good" icon="target" />
        </KpiPop>
        <KpiPop index={2} detail={<CustomerListDetail title="Customers at risk" sub="Valuable customers who have not bought for a while"
          rows={data.customers.filter((c) => ["At Risk", "Can't Lose Them"].includes(c.segment))} cur={cur}
          action="Contact them personally or send a targeted discount before they leave for good." />}>
          <Kpi label="At risk" value={risk.reduce((a, s) => a + s.customers, 0)} hint="valuable but not buying lately" tone={risk.length ? "danger" : ""} icon="alert" />
        </KpiPop>
        <KpiPop index={3} detail={<MovedDetail rows={data.moved_down} cur={cur} colors={colors} />}>
          <Kpi label="Moved down (90 days)" value={data.moved_down.length} hint="segment got worse since 3 months ago" tone={data.moved_down.length ? "warn" : ""} icon="down" />
        </KpiPop>
      </div>

      <div className="grid-2">
        <Card title="Segments" subtitle="Click a segment to filter the customer list">
          <Donut items={data.segments.map((s) => ({ label: s.segment, value: s.customers, color: s.color }))} centerValue={total} centerLabel="customers" />
        </Card>
        <Card title="Recency × Frequency/Monetary grid" subtitle="Number of customers in each score cell (R = 5 is most recent)">
          <HeatGrid grid={data.grid} />
        </Card>
      </div>

      <div className="seg-cards">
        {data.segments.map((s) => (
          <button key={s.segment} className={`seg-card ${segment === s.segment ? "active" : ""}`} style={{ borderTopColor: s.color }}
            onClick={() => setSegment(segment === s.segment ? null : s.segment)}>
            <div className="seg-top"><strong>{s.segment}</strong><span>{s.customers}</span></div>
            <p className="muted small">{s.description}</p>
            <dl className="dl tight">
              <dt>Revenue share</dt><dd>{s.revenue_share}%</dd>
              <dt>Avg. recency</dt><dd>{fmt(s.avg_recency_days)} days</dd>
              <dt>Avg. invoices</dt><dd>{fmt(s.avg_frequency, 1)}</dd>
              <dt>Avg. spend</dt><dd>{compact(s.avg_monetary, cur)}</dd>
            </dl>
            <p className="action"><b>Action:</b> {s.action}</p>
            {s.top_items.length > 0 && <p className="muted small">Popular: {s.top_items.join(", ")}</p>}
          </button>
        ))}
      </div>

      <div className="grid-2-1">
        <Card title={segment ? `${segment} (${rows.length})` : `All customers (${rows.length})`}
          actions={segment && <button className="btn ghost sm" onClick={() => setSegment(null)}>Clear filter</button>}>
          <div className="table-wrap">
            <table className="table compact">
              <thead><tr><th>Customer</th><th className="num">Recency</th><th className="num">Invoices</th><th className="num">Spent</th><th>R F M</th><th>Segment</th><th>Trend</th><th>Favourite</th></tr></thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id}>
                    <td>{c.name}</td>
                    <td className="num">{c.recency_days} d</td>
                    <td className="num">{c.frequency}</td>
                    <td className="num">{money(c.monetary, cur)}</td>
                    <td className="mono">{c.r} {c.f} {c.m}</td>
                    <td><Badge tone={SEG_TONE[c.segment]}>{c.segment}</Badge></td>
                    <td><Badge tone={TREND[c.trend][1]} title={c.previous_segment ? `was ${c.previous_segment}` : "new in the last 90 days"}>{TREND[c.trend][0]}</Badge></td>
                    <td className="small">{c.favourite_item || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <div className="stack">
          <Card title="Revenue by segment">
            <HBars rows={data.segments.map((s) => ({ label: s.segment, value: s.revenue, color: s.color }))} format={(v) => compact(v, cur)} />
          </Card>
          <Card title="Customers slipping" subtitle="Segment worse than 90 days ago, highest spend first">
            {data.moved_down.length === 0 ? <Empty title="No one moved down" /> : (
              <ul className="plain-list">
                {data.moved_down.map((m) => (
                  <li key={m.id}><strong>{m.name}</strong><span className="muted small">{m.from} → <span style={{ color: colors[m.to] }}>{m.to}</span> · {compact(m.monetary, cur)}</span></li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
      </>)}
    </>
  );
}

function HeatGrid({ grid }) {
  const max = Math.max(1, ...grid.flat());
  return (
    <div className="heat">
      <div className="heat-y">Recency</div>
      <div className="heat-grid">
        {[5, 4, 3, 2, 1].map((r) => (
          <div className="heat-row" key={r}>
            <span className="heat-label">{r}</span>
            {[1, 2, 3, 4, 5].map((fm) => {
              const v = grid[r - 1][fm - 1];
              return <div key={fm} className="heat-cell" style={{ background: `color-mix(in srgb, var(--c1) ${Math.round((v / max) * 85) + (v ? 8 : 0)}%, var(--surface-2))` }} title={`R=${r}, FM=${fm}: ${v}`}>{v || ""}</div>;
            })}
          </div>
        ))}
        <div className="heat-row labels"><span className="heat-label" />{[1, 2, 3, 4, 5].map((n) => <span key={n} className="heat-label">{n}</span>)}</div>
        <div className="heat-x">Frequency & monetary score</div>
      </div>
    </div>
  );
}

function SegmentDetail({ segments, onPick }) {
  return (
    <>
      <PopHead title="Customers by segment" sub="Click a segment to filter the list below" />
      <table className="table compact">
        <thead><tr><th>Segment</th><th className="num">Customers</th><th className="num">Share</th><th className="num">Revenue</th></tr></thead>
        <tbody>{segments.map((s) => (
          <tr key={s.segment} className="clickable" onClick={() => onPick(s.segment)}>
            <td><span className="swatch" style={{ background: s.color }} />{s.segment}</td>
            <td className="num">{s.customers}</td><td className="num">{s.share}%</td><td className="num">{s.revenue_share}%</td>
          </tr>
        ))}</tbody>
      </table>
    </>
  );
}

function CustomerListDetail({ title, sub, rows, cur, action }) {
  const sorted = [...rows].sort((a, b) => b.monetary - a.monetary);
  return (
    <>
      <PopHead title={title} sub={sub} />
      {sorted.length === 0 ? <p className="muted">No customers in this group.</p> : (
        <table className="table compact">
          <thead><tr><th>Customer</th><th className="num">Last bought</th><th className="num">Invoices</th><th className="num">Spent</th></tr></thead>
          <tbody>{sorted.slice(0, 10).map((c) => (
            <tr key={c.id}><td>{c.name}<div className="muted small">{c.segment}{c.favourite_item ? ` · likes ${c.favourite_item}` : ""}</div></td>
              <td className="num">{c.recency_days} d ago</td><td className="num">{c.frequency}</td><td className="num">{money(c.monetary, cur)}</td></tr>
          ))}</tbody>
        </table>
      )}
      {sorted.length > 10 && <p className="muted small">and {sorted.length - 10} more</p>}
      <p className="explain"><b>Suggested action:</b> {action}</p>
    </>
  );
}

function MovedDetail({ rows, cur, colors }) {
  return (
    <>
      <PopHead title="Customers slipping" sub="Their segment is worse than 90 days ago" />
      {rows.length === 0 ? <p className="muted">No customer moved to a worse segment.</p> : (
        <ul className="pop-list">{rows.map((m) => (
          <li key={m.id}><div className="row-between"><strong>{m.name}</strong><span>{compact(m.monetary, cur)}</span></div>
            <span className="small muted">{m.from} → <span style={{ color: colors[m.to] }}>{m.to}</span></span></li>
        ))}</ul>
      )}
    </>
  );
}

// Offer suggestions per segment: discount % and message (English and Bangla).
const OFFERS = {
  "Champions": { discount: 0, en: "Dear {name}, thank you for being one of our best customers! As a thank-you, you get early access to our new stock of {item} this week. - {shop}",
    bn: "প্রিয় {name}, আমাদের সেরা গ্রাহকদের একজন হওয়ার জন্য ধন্যবাদ! কৃতজ্ঞতা হিসেবে এই সপ্তাহে {item}-এর নতুন স্টক আপনি সবার আগে পাবেন। - {shop}" },
  "Loyal Customers": { discount: 5, en: "Dear {name}, thanks for shopping with us regularly. Enjoy {discount}% off {item} this week. - {shop}",
    bn: "প্রিয় {name}, নিয়মিত আমাদের সাথে কেনাকাটার জন্য ধন্যবাদ। এই সপ্তাহে {item}-এ {discount}% ছাড়। - {shop}" },
  "Potential Loyalists": { discount: 5, en: "Hi {name}! Get {discount}% off when you buy {item} with any other item this week. - {shop}",
    bn: "হ্যালো {name}! এই সপ্তাহে অন্য যেকোনো পণ্যের সাথে {item} কিনলে {discount}% ছাড়। - {shop}" },
  "New Customers": { discount: 10, en: "Welcome {name}! Thanks for your first visit. Here is {discount}% off your next purchase of {item}. - {shop}",
    bn: "স্বাগতম {name}! প্রথমবার আসার জন্য ধন্যবাদ। পরের বার {item} কিনলে {discount}% ছাড়। - {shop}" },
  "Promising": { discount: 5, en: "Hi {name}, {item} is now {discount}% off for you this week. See you soon! - {shop}",
    bn: "হ্যালো {name}, এই সপ্তাহে আপনার জন্য {item}-এ {discount}% ছাড়। শীঘ্রই দেখা হবে! - {shop}" },
  "Need Attention": { discount: 10, en: "Dear {name}, we have a special offer for you: {discount}% off {item} until Friday. - {shop}",
    bn: "প্রিয় {name}, আপনার জন্য বিশেষ অফার: শুক্রবার পর্যন্ত {item}-এ {discount}% ছাড়। - {shop}" },
  "About to Sleep": { discount: 10, en: "Hi {name}, it has been a while! Come back this week and get {discount}% off {item}. - {shop}",
    bn: "হ্যালো {name}, অনেক দিন দেখা নেই! এই সপ্তাহে আসুন, {item}-এ {discount}% ছাড় পাবেন। - {shop}" },
  "At Risk": { discount: 15, en: "Dear {name}, we miss you! Here is {discount}% off your favourite {item}, just for you this week. - {shop}",
    bn: "প্রিয় {name}, আপনাকে মিস করছি! এই সপ্তাহে শুধু আপনার জন্য প্রিয় {item}-এ {discount}% ছাড়। - {shop}" },
  "Can't Lose Them": { discount: 20, en: "Dear {name}, you have always been special to us. Please accept {discount}% off {item} - we would love to see you again. - {shop}",
    bn: "প্রিয় {name}, আপনি সবসময় আমাদের কাছে বিশেষ। {item}-এ {discount}% ছাড় গ্রহণ করুন - আবার আপনাকে দেখতে চাই। - {shop}" },
  "Hibernating": { discount: 10, en: "Hi {name}, new stock has arrived! Get {discount}% off {item} this week. - {shop}",
    bn: "হ্যালো {name}, নতুন স্টক এসেছে! এই সপ্তাহে {item}-এ {discount}% ছাড়। - {shop}" },
  "Lost": { discount: 15, en: "Hi {name}, we would love to have you back. Enjoy {discount}% off {item} on your next visit. - {shop}",
    bn: "হ্যালো {name}, আপনাকে আবার পেতে চাই। পরের বার এলে {item}-এ {discount}% ছাড়। - {shop}" },
};

function waNumber(phone) {
  const d = (phone || "").replace(/\D/g, "");
  if (d.startsWith("880")) return d;
  if (d.startsWith("01") && d.length === 11) return `88${d}`;
  return d;
}

function Offers({ data, user, notify }) {
  const segs = data.segments.map((s) => s.segment);
  const [seg, setSeg] = useState(segs.includes("At Risk") ? "At Risk" : segs[0]);
  const [lang, setLang] = useState("en");
  const [discount, setDiscount] = useState(OFFERS[seg]?.discount ?? 10);
  const [template, setTemplate] = useState(null);
  const [sent, setSent] = useState({});
  const shop = user.organization.name;
  const base = template ?? OFFERS[seg]?.[lang] ?? "";
  const people = data.customers.filter((c) => c.segment === seg).sort((a, b) => b.monetary - a.monetary);
  const info = data.segments.find((s) => s.segment === seg);
  const message = (c) => base.replaceAll("{name}", c.name.split(" ")[0]).replaceAll("{item}", c.favourite_item || (lang === "bn" ? "পছন্দের পণ্য" : "your favourite items"))
    .replaceAll("{discount}", String(discount)).replaceAll("{shop}", shop);
  const pickSeg = (s) => { setSeg(s); setDiscount(OFFERS[s]?.discount ?? 10); setTemplate(null); };
  const open = (c) => {
    const num = waNumber(c.phone);
    window.open(`https://wa.me/${num}?text=${encodeURIComponent(message(c))}`, "_blank", "noopener");
    setSent({ ...sent, [c.id]: true });
  };
  const copyAll = async () => {
    try {
      await navigator.clipboard.writeText(people.map((c) => `${c.name} (${c.phone || "no phone"}):\n${message(c)}`).join("\n\n"));
      notify("All messages copied.");
    } catch {
      notify("Copy failed.", "danger");
    }
  };
  return (
    <div className="grid-1-2">
      <Card title="Offer settings" subtitle="Each customer gets a message with their own favourite item">
        <div className="stack">
          <Field label="Segment">
            <select value={seg} onChange={(e) => pickSeg(e.target.value)}>
              {data.segments.map((s) => <option key={s.segment} value={s.segment}>{s.segment} ({s.customers})</option>)}
            </select>
          </Field>
          {info && <p className="muted small">{info.description} <b>Suggested:</b> {info.action}</p>}
          <div className="form-row">
            <Field label="Language">
              <select value={lang} onChange={(e) => { setLang(e.target.value); setTemplate(null); }}>
                <option value="en">English</option><option value="bn">বাংলা (Bangla)</option>
              </select>
            </Field>
            <Field label="Discount %"><input type="number" min="0" max="90" value={discount} onChange={(e) => setDiscount(e.target.value)} /></Field>
          </div>
          <Field label="Message" hint="{name}, {item}, {discount} and {shop} are filled in for each customer">
            <textarea rows="6" value={base} onChange={(e) => setTemplate(e.target.value)} />
          </Field>
          <div className="form-actions">
            {template !== null && <button className="btn ghost" onClick={() => setTemplate(null)}>Reset text</button>}
            <button className="btn ghost" onClick={copyAll} disabled={!people.length}>Copy all messages</button>
          </div>
        </div>
      </Card>
      <Card title={`${seg} · ${people.length} customer(s)`} subtitle="Opens WhatsApp with the message ready; you press send">
        {people.length === 0 ? <Empty title="No customers in this segment" /> : (
          <ul className="offer-list">{people.map((c) => (
            <li key={c.id}>
              <div className="row-between">
                <div><strong>{c.name}</strong> <span className="muted small">{c.phone || "no phone"} · last bought {c.recency_days} days ago · spent {compact(c.monetary, user.organization.currency)}</span></div>
                <button className={`btn sm ${sent[c.id] ? "ghost" : "primary"}`} onClick={() => open(c)} disabled={!c.phone}>
                  <Icon name="send" size={14} /> {sent[c.id] ? "Opened" : "WhatsApp"}
                </button>
              </div>
              <p className="offer-msg">{message(c)}</p>
            </li>
          ))}</ul>
        )}
      </Card>
    </div>
  );
}
