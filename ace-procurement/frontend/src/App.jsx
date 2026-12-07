import { useEffect, useState } from "react";
import { api, getToken, setToken } from "./api.js";
import Icon from "./icons.jsx";
import AuthPage from "./pages/AuthPage.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import DataEntry from "./pages/DataEntry.jsx";
import Forecast from "./pages/Forecast.jsx";
import Recommendations from "./pages/Recommendations.jsx";
import Analytics from "./pages/Analytics.jsx";
import Profile from "./pages/Profile.jsx";
import { LanguageContext, translate } from "./i18n.js";

const THEME_KEY = "ace_theme";
const LANGUAGE_KEY = "ace_language";
function readPreference(key, fallback) {
  try { return localStorage.getItem(key) || fallback; } catch { return fallback; }
}
const ROLE_LABEL = {
  organization_administrator: "Organization Administrator",
  procurement_officer: "Procurement Officer",
  inventory_manager: "Inventory Manager",
  finance_department: "Finance Department",
  institution_management: "Institution Management",
};

const PAGES = [
  { id: "dashboard", label: "Dashboard", icon: "grid", permission: "dashboard",
    title: "Procurement overview", sub: "What needs attention this week, and how the inventory is performing." },
  { id: "planning", label: "Planning", icon: "check", permission: "planning",
    title: "Inventory plan", sub: "Current forecasts, stock positions, and recommended replenishment actions." },
  { id: "forecast", label: "Demand forecast", icon: "forecast", permission: "forecast",
    title: "Demand forecast", sub: "Explore next-month demand, model confidence and the forecast error range." },
  { id: "inventory", label: "Inventory", icon: "box", permission: "inventory_view",
    title: "Inventory", sub: "Items, suppliers, supplier prices and current stock." },
  { id: "transactions", label: "Transactions", icon: "card", permission: "transactions_view",
    title: "Transactions", sub: "Record and review purchases, consumption and stock counts." },
  { id: "analytics", label: "Analytics", icon: "trend", permission: "analytics",
    title: "Analytics", sub: "Inventory valuation, stock movement, supplier pricing and risk signals." },
  { id: "profile", label: "Profile", icon: "user", permission: null,
    title: "Your profile", sub: "Personal details, account security and organization access." },
];

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(!!getToken());
  const [theme, setTheme] = useState(() => readPreference(THEME_KEY, "system"));
  const [language, setLanguage] = useState(() => readPreference(LANGUAGE_KEY, "en"));
  const [fontFamily, setFontFamily] = useState("inter");
  const [page, setPage] = useState(null);
  const [query, setQuery] = useState("");
  const [help, setHelp] = useState(false);
  const [transactionDraft, setTransactionDraft] = useState(null);

  useEffect(() => {
    if (!getToken()) return;
    api("/auth/me/")
      .then((currentUser) => {
        setUser(currentUser);
        setTheme(currentUser.theme || "system");
        setLanguage(currentUser.language || "en");
        setFontFamily(currentUser.organization.font_family || "inter");
      })
      .catch(() => setToken(null))
      .finally(() => setChecking(false));
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.lang = language;
    document.documentElement.dataset.fontFamily = fontFamily;
    try {
      localStorage.setItem(THEME_KEY, theme);
      localStorage.setItem(LANGUAGE_KEY, language);
    } catch { /* Preferences still apply for this session. */ }
  }, [theme, language, fontFamily]);

  function onAuth({ token, user }) {
    setToken(token);
    setUser(user);
    setTheme(user.theme || "system");
    setLanguage(user.language || "en");
    setFontFamily(user.organization.font_family || "inter");
    setPage(null);
  }

  function onUserChange(updatedUser) {
    setUser(updatedUser);
    setTheme(updatedUser.theme || theme);
    setLanguage(updatedUser.language || language);
    setFontFamily(updatedUser.organization?.font_family || fontFamily);
  }

  async function logout() {
    try { await api("/auth/logout/", { method: "POST" }); } catch { }
    setToken(null);
    setUser(null);
    setQuery("");
  }

  if (checking) return <p className="center muted">{translate("Loading…", language)}</p>;
  if (!user) return (
    <LanguageContext.Provider value={language}>
      <AuthPage onAuth={onAuth} onLanguageChange={setLanguage} />
    </LanguageContext.Provider>
  );

  const visible = PAGES.filter((p) => !p.permission || user.permissions?.includes(p.permission));
  const current = visible.find((p) => p.id === page) || visible[0];
  const canEditTransactions = user.permissions?.includes("transactions_edit");
  const canPlan = user.permissions?.includes("planning");
  const tr = (text) => translate(text, language);
  const initials = (user.display_name || user.username).slice(0, 2).toUpperCase();
  const go = (id) => { setPage(id); setQuery(""); };
  const searchable = current.id === "inventory" || current.id === "transactions";
  const preparePurchase = (item, recommendation, supplierId) => {
    setTransactionDraft({
      itemId: item.id,
      kind: "purchase",
      quantity: recommendation.recommended_quantity,
      unitPrice: recommendation.supplier?.unit_price ?? "",
      supplierId,
    });
    go("transactions");
  };
  const addHistory = (itemId) => {
    setTransactionDraft({ itemId, kind: "consumption" });
    go("transactions");
  };

  return (
    <LanguageContext.Provider value={language}>
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img className="brand-logo" src="/ace-procurement-logo.png" alt="ACE Procurement Intelligence" />
          <small className="brand-org">{user.organization.name}</small>
        </div>
        <nav>
          {visible.map((p) => (
            <button key={p.id} className={current.id === p.id ? "nav-item active" : "nav-item"}
                    onClick={() => go(p.id)} title={tr(p.label)} aria-label={tr(p.label)}>
              <Icon name={p.icon} /><span className="nav-label">{tr(p.label)}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-account">
          <button className="side-user" onClick={() => go("profile")} title={tr("Open profile")}>
            {user.avatar ? <img className="avatar avatar-image" src={user.avatar} alt="" /> : <span className="avatar">{initials}</span>}
            <div className="who"><strong>{user.display_name || user.username}</strong><small>{tr(ROLE_LABEL[user.role])}</small></div>
          </button>
          <button className="icon-btn logout-btn" onClick={logout} title={tr("Log out")} aria-label={tr("Log out")}>
            <Icon name="logout" size={18} />
          </button>
        </div>
      </aside>

      <div className={`content content-${current.id}`}>
        <main>
          <div className="page-head">
            <div className="page-copy">
              <h1 className="page-title"><span className="page-title-icon"><Icon name={current.icon} size={20} /></span>{tr(current.title)}</h1>
              <p className="muted page-sub">{tr(current.sub)}</p>
            </div>
            <div className="page-tools">
              {searchable && (
                <label className="search">
                  <Icon name="search" size={18} />
                  <input value={query} onChange={(e) => setQuery(e.target.value)}
                         placeholder={tr("Search items, suppliers, records…")} />
                </label>
              )}
              <button className="icon-btn help-btn" title={tr("Help")} aria-label={tr("Help")} onClick={() => setHelp(!help)}>
              <Icon name="help" />
              </button>
              {help && (
                <div className="popover" role="dialog">
                  <strong>{user.organization.name}</strong>
                  <p className="muted">{tr("Your stakeholder role controls which workspace sections and data-entry actions are available.")}</p>
                </div>
              )}
            </div>
          </div>
          {current.id === "dashboard" && <Dashboard onNavigate={go} canPlan={canPlan} />}
          {current.id === "planning" && <Recommendations onPreparePurchase={preparePurchase}
            onAddHistory={addHistory} canEditTransactions={canEditTransactions} />}
          {current.id === "inventory" && <DataEntry section="inventory" query={query}
            canEdit={user.permissions?.includes("inventory_edit")} />}
          {current.id === "transactions" && (
            <DataEntry section="transactions" query={query} transactionDraft={transactionDraft}
                       onDraftConsumed={() => setTransactionDraft(null)} canEdit={canEditTransactions} />
          )}
          {current.id === "forecast" && <Forecast />}
          {current.id === "analytics" && <Analytics onNavigate={go} canPlan={canPlan} />}
          {current.id === "profile" && <Profile user={user} onUserChange={onUserChange}
            theme={theme} language={language} onThemeChange={setTheme} onLanguageChange={setLanguage}
            fontFamily={fontFamily} onFontFamilyChange={setFontFamily} />}
        </main>
      </div>
    </div>
    </LanguageContext.Provider>
  );
}
