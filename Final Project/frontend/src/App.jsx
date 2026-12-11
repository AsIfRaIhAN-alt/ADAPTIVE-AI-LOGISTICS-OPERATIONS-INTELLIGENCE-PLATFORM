import { useCallback, useEffect, useState } from "react";
import { api, getToken, setToken, setUnauthorizedHandler } from "./api.js";
import Icon from "./components/icons.jsx";
import { Loading, Toast } from "./components/ui.jsx";
import Alerts from "./pages/Alerts.jsx";
import Auth from "./pages/Auth.jsx";
import Customers from "./pages/Customers.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import DataIO from "./pages/DataIO.jsx";
import Finance from "./pages/Finance.jsx";
import Forecast from "./pages/Forecast.jsx";
import Inventory from "./pages/Inventory.jsx";
import Market from "./pages/Market.jsx";
import Movements from "./pages/Movements.jsx";
import Profit from "./pages/Profit.jsx";
import PurchaseOrders from "./pages/PurchaseOrders.jsx";
import Recommendations from "./pages/Recommendations.jsx";
import RFM from "./pages/RFM.jsx";
import Sales from "./pages/Sales.jsx";
import Settings from "./pages/Settings.jsx";

const NAV = [
  { key: "dashboard", label: "Dashboard", icon: "dashboard", perm: "dashboard", page: Dashboard },
  { key: "alerts", label: "Alerts", icon: "bell", perm: "alerts", page: Alerts },
  { key: "inventory", label: "Inventory", icon: "box", perm: "inventory_view", page: Inventory },
  { key: "movements", label: "Purchases & stock", icon: "swap", perm: "inventory_view", page: Movements },
  { key: "sales", label: "Sales", icon: "cart", perm: "sales_view", page: Sales },
  { key: "customers", label: "Customers", icon: "users", perm: "customers", page: Customers },
  { key: "forecast", label: "Forecasts", icon: "trend", perm: "forecast", page: Forecast },
  { key: "market", label: "Market watch", icon: "search", perm: "forecast", page: Market },
  { key: "recommendations", label: "Purchase plan", icon: "bulb", perm: "recommendations", page: Recommendations },
  { key: "orders", label: "Purchase orders", icon: "clipboard", perm: "recommendations", page: PurchaseOrders },
  { key: "rfm", label: "RFM analysis", icon: "target", perm: "rfm", page: RFM },
  { key: "finance", label: "Finance", icon: "wallet", perm: "finance", page: Finance },
  { key: "profit", label: "Profit & pricing", icon: "tag", perm: "finance", page: Profit },
  { key: "data", label: "Import / export", icon: "upload", perm: "import_export", page: DataIO },
  { key: "settings", label: "Settings", icon: "settings", perm: null, page: Settings },
];

function readHash() {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const [key, query = ""] = raw.split("?");
  return { key: key || "dashboard", params: Object.fromEntries(new URLSearchParams(query)) };
}

function applyTheme(theme) {
  const dark = theme === "dark" || (theme === "system" && window.matchMedia?.("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

export default function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(Boolean(getToken()));
  const [route, setRoute] = useState(readHash());
  const [toast, setToast] = useState(null);
  const [menuOpen, setMenuOpen] = useState(false);

  const logoutLocal = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(logoutLocal);
    if (!getToken()) return;
    api("/auth/me/")
      .then(setUser)
      .catch(() => logoutLocal())
      .finally(() => setBooting(false));
  }, [logoutLocal]);

  useEffect(() => {
    const onHash = () => {
      setRoute(readHash());
      setMenuOpen(false);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => applyTheme(user?.theme || "system"), [user?.theme]);

  const notify = useCallback((message, tone = "good") => setToast({ message, tone }), []);
  const go = useCallback((key, params) => {
    const q = params ? `?${new URLSearchParams(params)}` : "";
    window.location.hash = `/${key}${q}`;
  }, []);

  if (booting) return <div className="boot"><Loading label="Opening ACE ProcureIQ…" /></div>;
  if (!user) {
    return <Auth onAuth={(token, u) => { setToken(token); setUser(u); go("dashboard"); }} />;
  }

  const allowed = NAV.filter((n) => (!n.perm || user.permissions.includes(n.perm)));
  const current = allowed.find((n) => n.key === route.key) || allowed[0];
  const Page = current.page;
  document.title = `${current.label} · ACE ProcureIQ`;

  const logout = async () => {
    try {
      await api("/auth/logout/", { method: "POST" });
    } catch {
      /* token may already be gone */
    }
    logoutLocal();
  };

  const toggleTheme = async () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    setUser({ ...user, theme: next });
    try {
      await api("/auth/me/", { method: "PATCH", body: { theme: next } });
    } catch {
      /* the local change still applies */
    }
  };

  return (
    <div className={`shell ${menuOpen ? "menu-open" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">ACE</div>
          <div>
            <strong>ACE ProcureIQ</strong>
            <span>{user.organization.name}</span>
          </div>
        </div>
        <nav>
          {allowed.map((n) => (
            <a key={n.key} href={`#/${n.key}`} className={`nav-link ${current.key === n.key ? "active" : ""}`}>
              <Icon name={n.icon} />
              {n.label}
            </a>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="me">
            <div className="avatar">{(user.display_name || user.username).slice(0, 1).toUpperCase()}</div>
            <div>
              <strong>{user.display_name}</strong>
              <span>{user.role_label}</span>
            </div>
          </div>
          <div className="foot-actions">
            <button className="icon-btn" onClick={toggleTheme} title="Switch light / dark" aria-label="Switch theme">
              <Icon name={document.documentElement.dataset.theme === "dark" ? "sun" : "moon"} />
            </button>
            <button className="icon-btn" onClick={logout} title="Log out" aria-label="Log out">
              <Icon name="logout" />
            </button>
          </div>
        </div>
      </aside>
      <div className="main">
        <div className="topbar">
          <button className="icon-btn" onClick={() => setMenuOpen(!menuOpen)} aria-label="Menu">
            <Icon name="menu" />
          </button>
          <strong>{current.label}</strong>
        </div>
        <main className="content">
          <Page user={user} setUser={setUser} params={route.params} go={go} notify={notify} />
        </main>
      </div>
      {menuOpen && <div className="scrim" onClick={() => setMenuOpen(false)} />}
      <Toast message={toast?.message} tone={toast?.tone} onDone={() => setToast(null)} />
    </div>
  );
}
