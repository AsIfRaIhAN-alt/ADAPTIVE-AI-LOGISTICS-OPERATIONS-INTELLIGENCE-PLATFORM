export const num = (v) => (v === null || v === undefined || v === "" ? 0 : Number(v));

export function fmt(v, digits = 0) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return Number(v).toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

export function money(v, currency = "BDT", digits = 0) {
  if (v === null || v === undefined) return "—";
  const symbol = currency === "BDT" ? "৳" : `${currency} `;
  const n = Number(v);
  const sign = n < 0 ? "-" : "";
  return `${sign}${symbol}${Math.abs(n).toLocaleString("en-US", { maximumFractionDigits: digits })}`;
}

export function compact(v, currency) {
  const n = Number(v || 0);
  const abs = Math.abs(n);
  const symbol = currency ? (currency === "BDT" ? "৳" : `${currency} `) : "";
  if (abs >= 1e7) return `${symbol}${(n / 1e7).toFixed(2)} Cr`;
  if (abs >= 1e5) return `${symbol}${(n / 1e5).toFixed(1)} L`;
  if (abs >= 1e3) return `${symbol}${(n / 1e3).toFixed(1)}k`;
  return `${symbol}${n.toFixed(0)}`;
}

export function pct(v, digits = 1, signed = true) {
  if (v === null || v === undefined) return "—";
  const n = Number(v);
  return `${signed && n > 0 ? "+" : ""}${n.toFixed(digits)}%`;
}

export function shortDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function monthName(label) {
  if (!label) return "";
  const [y, m] = label.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("en-GB", { month: "short", year: "2-digit" });
}

export function today() {
  const d = new Date();
  const off = d.getTimezoneOffset();
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 10);
}

export const RISK_LABEL = {
  understock: "Understock",
  overstock: "Overstock",
  expiry: "Expiry risk",
  ok: "Healthy",
  no_data: "No data",
};
