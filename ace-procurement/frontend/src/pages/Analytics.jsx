import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import Icon from "../icons.jsx";
import { useLanguage, useT } from "../i18n.js";

const MONTHS = 6;

function dateKey(date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-01`;
}

function money(value) {
  return `৳ ${Number(value || 0).toLocaleString("en-BD", { maximumFractionDigits: 0 })}`;
}

function Metric({ icon, label, value, note, tone }) {
  const t = useT();
  return (
    <div className="analytics-metric">
      <div className="analytics-metric-top">
        <span className={`analytics-metric-icon ${tone}`}><Icon name={icon} size={17} /></span>
        <span>{t(label)}</span>
      </div>
      <strong>{value}</strong>
      <small>{t(note)}</small>
    </div>
  );
}

function TurnoverChart({ months }) {
  const width = 620, height = 250, pad = { top: 18, right: 15, bottom: 34, left: 42 };
  const values = months.map((month) => month.turnover || 0);
  const max = Math.max(...values, .1) * 1.15;
  const chartWidth = width - pad.left - pad.right;
  const chartHeight = height - pad.top - pad.bottom;
  const slot = chartWidth / Math.max(months.length, 1);
  const barWidth = slot * .48;
  const y = (value) => pad.top + chartHeight * (1 - value / max);

  return (
    <svg className="analytics-chart" viewBox={`0 0 ${width} ${height}`} role="img"
         aria-label="Monthly inventory turnover over the last six completed months">
      {[0, .5, 1].map((step) => (
        <g key={step}>
          <line x1={pad.left} x2={width - pad.right} y1={y(max * step)} y2={y(max * step)} className="grid-line" strokeDasharray="3 4" />
          <text x={pad.left - 8} y={y(max * step) + 4} textAnchor="end" className="axis">{(max * step).toFixed(1)}x</text>
        </g>
      ))}
      {months.map((month, index) => {
        const x = pad.left + slot * index + (slot - barWidth) / 2;
        const value = month.turnover || 0;
        return (
          <g key={month.key}>
            <rect x={x} y={y(value)} width={barWidth} height={Math.max(0, pad.top + chartHeight - y(value))}
                  rx="5" className="turnover-bar" />
            <text x={x + barWidth / 2} y={height - 10} textAnchor="middle" className="axis">{month.label}</text>
          </g>
        );
      })}
    </svg>
  );
}

function SupplierComparison({ suppliers, itemCount }) {
  const t = useT();
  if (!suppliers.length) return <p className="empty-state">{t("No supplier price records yet. Add prices under Inventory to compare suppliers.")}</p>;

  const indexes = suppliers.filter((supplier) => supplier.priceIndex !== null).map((supplier) => supplier.priceIndex);
  const bestIndex = indexes.length ? Math.min(...indexes) : null;

  return (
    <div className="supplier-comparison">
      <div className="supplier-comparison-intro">
        <span className="supplier-index-guide">{t("PRICE INDEX")}</span>
        <p>{t("100 represents the lowest recorded price per item.")}</p>
      </div>
      {suppliers.map((supplier, index) => {
        const best = supplier.priceIndex !== null && supplier.priceIndex === bestIndex;
        const width = supplier.priceIndex === null || bestIndex === null
          ? 0
          : Math.min(100, (bestIndex / supplier.priceIndex) * 100);
        const initials = supplier.name.split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase();
        return (
          <article className={`supplier-profile${best ? " best" : ""}`} key={supplier.id}>
            <div className="supplier-profile-head">
              <span className="supplier-rank">{String(index + 1).padStart(2, "0")}</span>
              <span className={`supplier-avatar supplier-avatar-${index % 4}`}>{initials}</span>
              <div className="supplier-name">
                <strong>{supplier.name}</strong>
                <small>{t(best ? "Lowest average price index" : supplier.priceIndex === null ? "No recorded price data" : "Price data available")}</small>
              </div>
              <div className="supplier-index-value">
                <small>{t("INDEX")}</small>
                <strong>{supplier.priceIndex === null ? "—" : supplier.priceIndex.toFixed(0)}</strong>
              </div>
            </div>
            <div className="supplier-profile-facts">
              <div><small>{t("LEAD TIME")}</small><strong>{supplier.delivery_days} {t("days")}</strong></div>
              <div><small>{t("PRICED ITEMS")}</small><strong>{supplier.pricedItems} / {itemCount}</strong></div>
              <span className={`supplier-status${best ? " best" : supplier.priceIndex === null ? " unknown" : ""}`}>
                {t(best ? "Best index" : supplier.priceIndex === null ? "Unpriced" : "Compared")}
              </span>
            </div>
            <div className="supplier-track" aria-hidden="true">
              <span style={{ width: `${width}%` }} />
            </div>
          </article>
        );
      })}
    </div>
  );
}

export default function Analytics({ onNavigate, canPlan = true }) {
  const t = useT();
  const language = useLanguage();
  const [source, setSource] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api("/items/"),
      api("/suppliers/"),
      api("/prices/"),
      api("/transactions/"),
      api("/recommendations/"),
    ])
      .then(([items, suppliers, prices, transactions, result]) => {
        setSource({ items, suppliers, prices, transactions, recommendations: result.recommendations });
      })
      .catch((err) => setError(err.message));
  }, []);

  const analytics = useMemo(() => {
    if (!source) return null;

    const now = new Date();
    const currentMonth = new Date(now.getFullYear(), now.getMonth(), 1);
    const monthStarts = Array.from({ length: MONTHS }, (_, index) =>
      new Date(currentMonth.getFullYear(), currentMonth.getMonth() - MONTHS + index, 1));
    const startKey = dateKey(monthStarts[0]);
    const endKey = dateKey(currentMonth);
    const monthData = monthStarts.map((start) => ({
      key: dateKey(start),
      label: start.toLocaleString("en", { month: "short" }),
      consumptionValue: 0,
      closingValue: 0,
      turnover: null,
    }));

    const latestByPair = new Map();
    [...source.prices].sort((a, b) =>
      a.recorded_on.localeCompare(b.recorded_on) || a.id - b.id
    ).forEach((price) => {
      latestByPair.set(`${price.item}:${price.supplier}`, {
        itemId: price.item,
        supplierId: price.supplier,
        price: Number(price.unit_price),
      });
    });

    const itemPrices = new Map();
    const itemSupplierPrices = new Map();
    latestByPair.forEach((entry) => {
      const current = itemPrices.get(entry.itemId);
      if (current === undefined || entry.price < current) itemPrices.set(entry.itemId, entry.price);
      const bySupplier = itemSupplierPrices.get(entry.itemId) || [];
      bySupplier.push(entry);
      itemSupplierPrices.set(entry.itemId, bySupplier);
    });

    const spendBySupplier = new Map();
    source.transactions.forEach((transaction) => {
      if (transaction.date >= startKey && transaction.date < endKey) {
        const monthIndex = monthData.findIndex((month) => month.key === transaction.date.slice(0, 7) + "-01");
        if (transaction.kind === "consumption" && monthIndex !== -1) {
          const unitCost = itemPrices.get(transaction.item) || 0;
          monthData[monthIndex].consumptionValue += Number(transaction.quantity) * unitCost;
        }
        if (transaction.kind === "purchase" && transaction.supplier) {
          spendBySupplier.set(
            transaction.supplier,
            (spendBySupplier.get(transaction.supplier) || 0) + Number(transaction.quantity) * Number(transaction.unit_price || 0),
          );
        }
      }
    });

    const transactionsByItem = new Map();
    source.transactions.forEach((transaction) => {
      const rows = transactionsByItem.get(transaction.item) || [];
      rows.push(transaction);
      transactionsByItem.set(transaction.item, rows);
    });
    transactionsByItem.forEach((rows) =>
      rows.sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id)
    );
    monthData.forEach((month, index) => {
      const cutoff = dateKey(new Date(monthStarts[index].getFullYear(), monthStarts[index].getMonth() + 1, 1));
      source.items.forEach((item) => {
        const rows = transactionsByItem.get(item.id) || [];
        let stock = 0;
        for (const transaction of rows) {
          if (transaction.date >= cutoff) break;
          if (transaction.kind === "purchase") stock += Number(transaction.quantity);
          if (transaction.kind === "consumption") stock -= Number(transaction.quantity);
          if (transaction.kind === "inventory_count") stock = Number(transaction.quantity);
        }
        month.closingValue += Math.max(stock, 0) * (itemPrices.get(item.id) || 0);
      });
      month.turnover = month.closingValue > 0 ? month.consumptionValue / month.closingValue : null;
    });

    const inventoryValue = source.items.reduce((total, item) =>
      total + Math.max(Number(item.current_stock), 0) * (itemPrices.get(item.id) || 0), 0);
    const valuedItemCount = source.items.filter((item) => itemPrices.has(item.id)).length;
    const averageInventoryValue = monthData.reduce((total, month) => total + month.closingValue, 0) / MONTHS;
    const consumptionValue = monthData.reduce((total, month) => total + month.consumptionValue, 0);
    const turnover = averageInventoryValue > 0 ? consumptionValue / averageInventoryValue : null;

    const cheapestByItem = new Map();
    itemSupplierPrices.forEach((entries, itemId) => {
      cheapestByItem.set(itemId, Math.min(...entries.map((entry) => entry.price)));
    });
    const supplierScores = new Map();
    latestByPair.forEach((entry) => {
      const best = cheapestByItem.get(entry.itemId);
      if (!best) return;
      const score = supplierScores.get(entry.supplierId) || { ratios: new Set(), ratioTotal: 0 };
      score.ratios.add(entry.itemId);
      score.ratioTotal += (entry.price / best) * 100;
      supplierScores.set(entry.supplierId, score);
    });
    const supplierComparison = source.suppliers.map((supplier) => {
      const score = supplierScores.get(supplier.id);
      return {
        ...supplier,
        pricedItems: score?.ratios.size || 0,
        priceIndex: score?.ratios.size ? score.ratioTotal / score.ratios.size : null,
      };
    }).sort((a, b) => {
      if (a.priceIndex === null) return 1;
      if (b.priceIndex === null) return -1;
      return a.priceIndex - b.priceIndex;
    });
    const topSupplierId = [...spendBySupplier.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];
    const topSupplier = source.suppliers.find((supplier) => supplier.id === topSupplierId);

    return {
      items: source.items,
      recommendations: source.recommendations,
      months: monthData,
      inventoryValue,
      valuedItemCount,
      turnover,
      activeSuppliers: source.suppliers.length,
      topSupplier: topSupplier?.name || "—",
      topSupplierSpend: topSupplierId ? spendBySupplier.get(topSupplierId) : 0,
      supplierComparison,
      alerts: source.recommendations.filter((recommendation) =>
        recommendation.risk !== "ok" || recommendation.forecast.confidence === "low"),
      periodLabel: `${monthData[0].label}–${monthData[monthData.length - 1].label}`,
    };
  }, [source]);

  if (error) return <p className="err box">{t(error)}</p>;
  if (!analytics) return <p className="muted">{t("Loading analytics…")}</p>;

  return (
    <div className="analytics-page">
      <div className="analytics-kpis">
        <Metric icon="card" tone="blue" label="Inventory value"
                value={money(analytics.inventoryValue)}
                note={`${t("Based on recorded prices")} · ${analytics.valuedItemCount}/${analytics.items.length} ${t("items valued")}`} />
        <Metric icon="trend" tone="purple" label="Stock turnover"
                value={analytics.turnover === null ? "—" : `${analytics.turnover.toFixed(1)}x`}
                note={`${analytics.periodLabel} · ${t("consumption value / average stock")}`} />
        <Metric icon="box" tone="green" label="Active suppliers"
                value={analytics.activeSuppliers} note="In this organization" />
        <Metric icon="cart" tone="orange" label="Top supplier"
                value={analytics.topSupplier} note={analytics.topSupplierSpend ? `${money(analytics.topSupplierSpend)} ${t("in purchases")}` : "No recent purchase spend"} />
      </div>

      <div className="analytics-grid">
        <section className="card analytics-card">
          <div className="card-head">
            <div><h3>{t("Stock turnover rate")}</h3><p className="muted">{t("Monthly consumption value ÷ closing inventory value")}</p></div>
            <span className="chart-period">{t("Last 6 completed months")}</span>
          </div>
          {analytics.months.some((month) => month.turnover !== null)
            ? <TurnoverChart months={analytics.months} />
            : <p className="empty-state">{t("Not enough priced consumption and stock history to calculate turnover.")}</p>}
        </section>

        <section className="card analytics-card">
          <div className="card-head">
            <div><h3>{t("Supplier comparison")}</h3><p className="muted">{t("Recorded pricing, catalog coverage, and registered lead time")}</p></div>
          </div>
          <SupplierComparison suppliers={analytics.supplierComparison} itemCount={analytics.items.length} />
          <p className="analytics-note">{t("This view compares price records and registered lead times only. On-time delivery and quality ratings are not tracked.")}</p>
        </section>
      </div>

      <section className="card analytics-alerts">
        <div className="smart-alerts-heading">
          <div className="smart-alerts-title">
            <span className="smart-alerts-icon"><Icon name="bell" size={18} /></span>
            <div><h3>{t("Smart alerts & recommendations")}</h3><p>{t("Prioritized signals from stock and demand history")}</p></div>
          </div>
          <div className="smart-alerts-tools">
            <span className="smart-alerts-count"><strong>{analytics.alerts.length}</strong><small>{t("TO REVIEW")}</small></span>
            {canPlan && <button className="text-action" onClick={() => onNavigate?.("planning")}>{t("Open planning")} <span aria-hidden="true">→</span></button>}
          </div>
        </div>
        {analytics.alerts.length === 0 && <p className="empty-state">{t("No active alerts for items with forecast history.")}</p>}
        <div className="analytics-alert-list">
          {analytics.alerts.slice(0, 5).map((recommendation) => {
            const lowConfidence = recommendation.forecast.confidence === "low";
            const severity = recommendation.risk === "shortage" ? "high"
              : recommendation.risk === "overstock" ? "medium" : "low";
            const title = recommendation.risk === "shortage" ? "Stockout risk"
              : recommendation.risk === "overstock" ? "Excess stock" : "Low-confidence forecast";
            const detail = recommendation.risk === "shortage"
              ? language === "bn"
                ? `${recommendation.current_stock} ${recommendation.unit} মজুত · ${recommendation.cover_days ?? "—"} দিনের মজুত · প্রস্তাবিত ক্রয় ${recommendation.recommended_quantity} ${recommendation.unit}।`
                : `${recommendation.current_stock} ${recommendation.unit} on hand · ${recommendation.cover_days ?? "—"} days cover · suggested buy ${recommendation.recommended_quantity} ${recommendation.unit}.`
              : recommendation.risk === "overstock"
                ? language === "bn"
                  ? `পূর্বাভাসকৃত ${recommendation.forecast.forecast} ${recommendation.unit} চাহিদার বিপরীতে ${recommendation.current_stock} ${recommendation.unit} মজুত আছে।`
                  : `${recommendation.current_stock} ${recommendation.unit} on hand against forecast demand of ${recommendation.forecast.forecast} ${recommendation.unit}.`
                : language === "bn"
                  ? `পূর্বাভাসে ${recommendation.forecast.history_months} মাসের চাহিদার ইতিহাস ব্যবহার হয়েছে; সিদ্ধান্তের আগে যাচাই করুন।`
                  : `Forecast uses ${recommendation.forecast.history_months} month(s) of demand history; review before relying on it.`;
            return (
              <article className={`analytics-alert ${severity}`} key={recommendation.item_id}>
                <span className={`smart-alert-icon ${severity}`}><Icon name={lowConfidence ? "forecast" : "alert"} size={17} /></span>
                <div className="smart-alert-copy">
                  <div className="smart-alert-item">
                    <strong>{recommendation.item}</strong>
                    <span className={`smart-alert-type ${severity}`}>{t(title)}</span>
                  </div>
                  <p>{detail}</p>
                </div>
                {canPlan && <button type="button" className="smart-alert-action"
                        aria-label={`Review ${recommendation.item} in planning`}
                        onClick={() => onNavigate?.("planning")}>
                  {t("Review")} <span aria-hidden="true">→</span>
                </button>}
              </article>
            );
          })}
        </div>
      </section>
    </div>
  );
}
