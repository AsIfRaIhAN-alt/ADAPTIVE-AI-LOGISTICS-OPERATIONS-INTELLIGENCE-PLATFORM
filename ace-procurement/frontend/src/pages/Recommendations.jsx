import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import Icon from "../icons.jsx";
import { useT } from "../i18n.js";

const RISK_LABEL = { shortage: "Stockout", overstock: "Overstock", ok: "Optimal" };
const RISK_CLASS = { shortage: "bad", overstock: "warn", ok: "good" };

function actionFor(recommendation) {
  if (!recommendation) return { label: "Record usage", tone: "neutral" };
  if (recommendation.recommended_quantity > 0) return { label: "Reorder", tone: "primary" };
  if (recommendation.risk === "overstock") return { label: "Reduce", tone: "warn" };
  return { label: "Hold", tone: "neutral" };
}

function exportCsv(items, recommendations) {
  const byItem = new Map(recommendations.map((recommendation) => [recommendation.item_id, recommendation]));
  const rows = [
    ["Item", "Item ID", "Current stock", "Forecast demand", "Recommended quantity", "Risk", "Order by", "Supplier"],
    ...items.map((item) => {
      const recommendation = byItem.get(item.id);
      return [
        item.name,
        item.id,
        item.current_stock,
        recommendation?.forecast.forecast ?? "",
        recommendation?.recommended_quantity ?? "",
        recommendation?.risk ?? "no_history",
        recommendation?.order_by ?? "",
        recommendation?.supplier?.name ?? "",
      ];
    }),
  ];
  const csv = `\uFEFF${rows.map((row) =>
    row.map((value) => `"${String(value ?? "").replaceAll('"', '""')}"`).join(",")
  ).join("\r\n")}`;
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `ace-inventory-plan-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function PlanMetric({ label, value, note, tone, icon }) {
  const t = useT();
  return (
    <div className="plan-metric">
      <div className={`plan-metric-icon ${tone}`}><Icon name={icon} size={16} /></div>
      <div><small>{t(label)}</small><strong>{value}</strong><span>{t(note)}</span></div>
    </div>
  );
}

export default function Recommendations({ onPreparePurchase, onAddHistory, canEditTransactions = true }) {
  const t = useT();
  const [items, setItems] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [riskFilter, setRiskFilter] = useState("all");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [selectedId, setSelectedId] = useState(null);

  useEffect(() => {
    Promise.all([api("/items/"), api("/suppliers/"), api("/recommendations/")])
      .then(([itemRows, supplierRows, result]) => {
        setItems(itemRows);
        setSuppliers(supplierRows);
        setRecommendations(result.recommendations);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const recommendationsByItem = useMemo(
    () => new Map(recommendations.map((recommendation) => [recommendation.item_id, recommendation])),
    [recommendations],
  );
  const filteredItems = useMemo(() => {
    const text = query.trim().toLowerCase();
    return items.filter((item) => {
      const recommendation = recommendationsByItem.get(item.id);
      const riskMatch = riskFilter === "all" || (riskFilter === "no_history" ? !recommendation : recommendation?.risk === riskFilter);
      return riskMatch && (!text || item.name.toLowerCase().includes(text) || String(item.id).includes(text));
    });
  }, [items, query, recommendationsByItem, riskFilter]);

  if (error) return <p className="err box">{error}</p>;
  if (loading) return <p className="muted">{t("Loading your inventory plan…")}</p>;

  const shortageCount = recommendations.filter((recommendation) => recommendation.risk === "shortage").length;
  const atRisk = recommendations.filter((recommendation) => recommendation.risk !== "ok").length;
  const inStockCount = items.filter((item) => Number(item.current_stock) > 0).length;
  const forecastPercent = items.length ? Math.round((recommendations.length / items.length) * 100) : 0;
  const inStockPercent = items.length ? Math.round((inStockCount / items.length) * 100) : 0;
  const selected = recommendationsByItem.get(selectedId);
  const priorityRecommendations = recommendations
    .filter((recommendation) =>
      recommendation.recommended_quantity > 0 ||
      recommendation.risk === "overstock" ||
      recommendation.forecast.confidence === "low")
    .slice(0, 5);

  function runAction(item, recommendation) {
    if (!recommendation) {
      onAddHistory?.(item.id);
      return;
    }
    if (recommendation.recommended_quantity > 0) {
      const supplier = suppliers.find((entry) => entry.name === recommendation.supplier?.name);
      onPreparePurchase?.(item, recommendation, supplier?.id ?? "");
      return;
    }
    setSelectedId(item.id);
  }

  function actionButton(item, recommendation, compact = false) {
    const action = actionFor(recommendation);
    if (!canEditTransactions) {
      return <span className={`plan-action ${action.tone}${compact ? " compact" : ""} read-only`}>{t(action.label)}</span>;
    }
    return (
      <button className={`plan-action ${action.tone}${compact ? " compact" : ""}`}
              onClick={(event) => {
                event.stopPropagation();
                runAction(item, recommendation);
              }}>
        {t(action.label)}
      </button>
    );
  }

  return (
    <div className="planning-page">
      <div className="planning-metrics">
        <PlanMetric icon="box" label="In-stock rate" value={`${inStockPercent}%`}
                    note={`${inStockCount} ${t("of")} ${items.length} ${t("items currently stocked")}`} tone="teal" />
        <PlanMetric icon="alert" label="Items at risk" value={atRisk}
                    note={`${shortageCount} ${t("need replenishment")} · ${items.length - recommendations.length} ${t("unforecast")}`} tone="rose" />
        <PlanMetric icon="forecast" label="Forecast coverage" value={`${forecastPercent}%`}
                    note={`${recommendations.length} ${t("of")} ${items.length} ${t("items forecast")}`} tone="blue" />
        <PlanMetric icon="cart" label="Active suppliers" value={suppliers.length}
                    note="Available to this organization" tone="gold" />
      </div>

      <div className="planning-layout">
        <section className="card plan-table-card">
          <div className="plan-card-head">
            <div>
              <h3>{t("Item-level inventory")}</h3>
              <p className="muted">{t("Current stock positions and recommended actions")}</p>
            </div>
            <div className="plan-toolbar">
              <div className="filter-control">
                <button className={`outline-btn${riskFilter !== "all" ? " selected" : ""}`}
                        aria-expanded={filtersOpen} onClick={() => setFiltersOpen(!filtersOpen)}>
                  <Icon name="filter" size={16} /> {t("Filters")}
                  {riskFilter !== "all" && <span className="filter-count">1</span>}
                </button>
                {filtersOpen && (
                  <div className="filter-popover">
                    <label htmlFor="plan-risk-filter">{t("Risk status")}</label>
                    <select id="plan-risk-filter" value={riskFilter} onChange={(event) => setRiskFilter(event.target.value)}>
                      <option value="all">{t("All items")}</option>
                      <option value="shortage">{t("Stockout")}</option>
                      <option value="overstock">{t("Overstock")}</option>
                      <option value="ok">{t("Optimal")}</option>
                      <option value="no_history">{t("No forecast history")}</option>
                    </select>
                    <button className="filter-reset" onClick={() => { setRiskFilter("all"); setFiltersOpen(false); }}>
                      {t("Clear filters")}
                    </button>
                  </div>
                )}
              </div>
              <button className="outline-btn export-btn" onClick={() => exportCsv(filteredItems, recommendations)}>
                <Icon name="download" size={16} /> {t("Export report")}
              </button>
            </div>
          </div>

          <label className="plan-search">
            <Icon name="search" size={17} />
            <input value={query} onChange={(event) => setQuery(event.target.value)}
                   placeholder={t("Search products or item ID")} aria-label={t("Search inventory plan")} />
          </label>

          <div className="table-scroll">
            <table className="plan-table">
              <thead><tr><th>{t("Product name")}</th><th>{t("Item ID")}</th><th className="num">{t("Current stock")}</th>
                <th className="num">{t("Forecast demand")}</th><th>{t("Recommended action")}</th><th>{t("Risk indicator")}</th></tr></thead>
              <tbody>
                {filteredItems.map((item) => {
                  const recommendation = recommendationsByItem.get(item.id);
                  const risk = recommendation?.risk || "no_history";
                  return (
                    <tr key={item.id} className={selectedId === item.id ? "selected" : ""}
                        onClick={() => recommendation && setSelectedId(selectedId === item.id ? null : item.id)}>
                      <td><strong>{item.name}</strong><small className="table-sub">{item.unit}</small></td>
                      <td><span className="item-reference">#{item.id}</span></td>
                      <td className="num">{item.current_stock}</td>
                      <td className="num">{recommendation ? recommendation.forecast.forecast : "—"}</td>
                      <td>{actionButton(item, recommendation)}</td>
                      <td><span className={`badge ${RISK_CLASS[risk] || "neutral"}`}>
                        {t(RISK_LABEL[risk] || "No history")}
                      </span></td>
                    </tr>
                  );
                })}
                {!filteredItems.length && <tr><td colSpan="6" className="muted">{t("No items match these filters.")}</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="plan-table-foot">
            <span>{t("Showing")} {filteredItems.length} {t("of")} {items.length} {t("items")}</span>
            <span>{t("Stock values are calculated from purchase, usage, and count records.")}</span>
          </div>
        </section>

        <aside className="card ai-recommendations">
          <div className="ai-rec-head">
            <span className="ai-spark"><Icon name="forecast" size={17} /></span>
            <div><h3>{t("AI recommendations")}</h3><p>{t("Priority actions for today")}</p></div>
          </div>
          {!priorityRecommendations.length && <p className="empty-state">{t("No priority recommendations yet. Add consumption history to generate a forecast.")}</p>}
          {priorityRecommendations.map((recommendation, index) => {
            const item = items.find((entry) => entry.id === recommendation.item_id);
            if (!item) return null;
            const severity = recommendation.risk === "shortage" ? "high"
              : recommendation.risk === "overstock" ? "medium" : "low";
            return (
              <article className={`ai-rec-item ${selectedId === item.id ? "active" : ""}`} key={item.id}>
                <div className="ai-rec-summary">
                  <span className={`priority-label ${severity}`}>{t(severity)}</span>
                  <div><strong>{item.name}</strong>
                    <p>{recommendation.recommended_quantity > 0
                      ? `${t("Reorder")} ${recommendation.recommended_quantity} ${item.unit}`
                      : recommendation.risk === "overstock" ? t("Reduce future purchasing") : t("Monitor demand trend")}</p>
                    <small>{t(recommendation.reasoning[0])}</small>
                  </div>
                </div>
                <div className="ai-rec-bottom">
                  <span>{recommendation.supplier?.name || t("Supplier not priced")}</span>
                  {actionButton(item, recommendation, true)}
                </div>
              </article>
            );
          })}
        </aside>
      </div>

      {selected && (
        <section className="card plan-detail">
          <div className="detail-heading">
            <div><span className="eyebrow">{t("Recommendation details")}</span><h3>{selected.item}</h3></div>
            <span className={`badge ${RISK_CLASS[selected.risk]}`}>{t(RISK_LABEL[selected.risk])}</span>
          </div>
          <div className="detail-stats">
            <div><span>{t("Recommended buy")}</span><strong>{selected.recommended_quantity} {selected.unit}</strong></div>
            <div><span>{t("Current stock")}</span><strong>{selected.current_stock} {selected.unit}</strong></div>
            <div><span>{t("Stock cover")}</span><strong>{selected.cover_days === null ? "—" : `${selected.cover_days} ${t("days")}`}</strong></div>
            <div><span>{t("Suggested supplier")}</span><strong>{selected.supplier?.name ?? t("No price data")}</strong></div>
          </div>
          <div className="detail-reasoning">
            <strong>{t("Why this recommendation")}</strong>
            <ul>{selected.reasoning.map((line, index) => <li key={index}>{line}</li>)}</ul>
          </div>
        </section>
      )}
    </div>
  );
}
