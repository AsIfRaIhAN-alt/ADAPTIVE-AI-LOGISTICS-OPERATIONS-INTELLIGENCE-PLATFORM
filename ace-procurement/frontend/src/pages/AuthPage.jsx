import { useState } from "react";
import { api, ApiError } from "../api.js";
import { useLanguage, useT } from "../i18n.js";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
function validateRegister(f) {
  const e = {};
  if (f.organization_name.trim().length < 3) e.organization_name = "At least 3 characters.";
  if (!/^[\w.@+-]{3,150}$/.test(f.username)) e.username = "3+ characters: letters, digits and . @ + - _ only.";
  if (!EMAIL_RE.test(f.email)) e.email = "Enter a valid email address.";
  if (f.password.length < 8) e.password = "At least 8 characters.";
  else if (/^\d+$/.test(f.password)) e.password = "Password cannot be only digits.";
  if (f.password2 !== f.password) e.password2 = "Passwords do not match.";
  return e;
}

export default function AuthPage({ onAuth, onLanguageChange }) {
  const t = useT();
  const language = useLanguage();
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({
    organization_name: "", username: "", email: "", password: "", password2: "",
  });
  const [errors, setErrors] = useState({});
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k) => (ev) => setForm({ ...form, [k]: ev.target.value });

  async function submit(ev) {
    ev.preventDefault();
    setMessage("");
    let local = {};
    if (mode === "register") local = validateRegister(form);
    else {
      if (!form.username) local.username = "Required.";
      if (!form.password) local.password = "Required.";
    }
    setErrors(local);
    if (Object.keys(local).length) return;

    setBusy(true);
    try {
      const body = mode === "login"
        ? { username: form.username, password: form.password }
        : { ...form, language };
      const data = await api(mode === "login" ? "/auth/login/" : "/auth/register/", { method: "POST", body });
      onAuth(data);
    } catch (err) {
      if (err instanceof ApiError) {
        const fe = {};
        for (const [k, v] of Object.entries(err.fields)) fe[k] = Array.isArray(v) ? v.join(" ") : String(v);
        setErrors(fe);
        if (!Object.keys(fe).length) setMessage(err.message);
      } else setMessage("Unexpected error.");
    } finally {
      setBusy(false);
    }
  }

  const field = (key, label, type = "text", autoComplete) => (
    <label className="auth-field">
      {label}
      <input type={type} value={form[key]} onChange={set(key)} autoComplete={autoComplete} />
      {errors[key] && <span className="err">{t(errors[key])}</span>}
    </label>
  );

  return (
    <div className={`auth-page auth-${mode}`}>
      <div className="auth-orb auth-orb-one" aria-hidden="true" />
      <div className="auth-orb auth-orb-two" aria-hidden="true" />
      <div className="auth-layout">
        <section className="auth-showcase" aria-label="Procurement workspace preview">
          <div className="auth-brand">
            <img className="auth-logo" src="/ace-procurement-logo.png" alt="ACE Procurement Intelligence" />
          </div>
          <div className="auth-visual-scene">
            <span className="auth-kicker"><i /> {t("PROCUREMENT AT A GLANCE")}</span>
            <div className="auth-dashboard-window">
              <div className="preview-window-bar">
                <span /><span /><span />
                <small>{t("WORKSPACE PREVIEW")}</small>
              </div>
              <div className="preview-window-body">
                <div className="preview-heading">
                  <div><small>{t("OVERVIEW")}</small><strong>{t("Procurement workspace")}</strong></div>
                  <span className="preview-period">6 MONTHS</span>
                </div>
                <div className="preview-metrics">
                  <div className="preview-metric">
                    <small>{t("STOCK POSITIONS")}</small>
                    <div className="preview-stock-lines"><i /><i /><i /></div>
                    <span className="preview-meter"><i /></span>
                  </div>
                  <div className="preview-metric">
                    <small>{t("DEMAND PATTERNS")}</small>
                    <div className="preview-bars" aria-hidden="true">
                      <i /><i /><i /><i /><i /><i /><i /><i />
                    </div>
                    <span className="preview-meter preview-meter-blue"><i /></span>
                  </div>
                </div>
                <div className="preview-chart-head">
                  <strong>{t("Demand movement")}</strong><span>{t("HISTORY")} <i /> {t("OUTLOOK")} <b /></span>
                </div>
                <svg className="preview-chart" viewBox="0 0 520 156" fill="none" aria-hidden="true">
                  <path className="preview-chart-grid" d="M0 24.5H520M0 66.5H520M0 108.5H520" />
                  <path className="preview-chart-area" d="M10 112C46 104 48 73 83 82S127 113 165 88 211 47 247 68s45 46 78 22 42-49 77-37 50 30 88 5 20-30 30-34v123H10z" />
                  <path className="preview-chart-line" d="M10 112C46 104 48 73 83 82S127 113 165 88 211 47 247 68s45 46 78 22 42-49 77-37 50 30 88 5 20-30 30-34" />
                  <path className="preview-chart-forecast" d="M490 44c10-8 17-11 30-15" />
                  <circle cx="490" cy="44" r="4" className="preview-chart-dot" />
                  <circle cx="520" cy="29" r="4" className="preview-chart-dot preview-chart-dot-forecast" />
                </svg>
                <div className="preview-footer">
                  <span><i /> {t("Demand outlook")}</span><span><i /> {t("Inventory health")}</span><span><i /> {t("Supplier insights")}</span>
                </div>
              </div>
            </div>
            <div className="preview-float-card">
              <span className="preview-float-icon"><i /><i /><i /></span>
              <div><small>{t("DEMAND SIGNAL")}</small><strong>{t("Ready to explore")}</strong></div>
              <span className="preview-float-arrow">↗</span>
            </div>
          </div>
          <span className="auth-decoration auth-decoration-one" aria-hidden="true" />
          <span className="auth-decoration auth-decoration-two" aria-hidden="true" />
        </section>

        <section className="auth-main">
          <div className="auth-language-switch" role="group" aria-label={t("Language")}>
            <button type="button" className={language === "en" ? "selected" : ""}
              onClick={() => onLanguageChange?.("en")}>EN</button>
            <button type="button" className={language === "bn" ? "selected" : ""}
              onClick={() => onLanguageChange?.("bn")}>বাংলা</button>
          </div>
          <img className="auth-mobile-logo" src="/ace-procurement-logo.png" alt="ACE Procurement Intelligence" />
          <div key={mode} className="auth-card">
            <span className="auth-welcome">{t(mode === "login" ? "WELCOME BACK" : "GET STARTED")}</span>
            <h2 className="auth-form-title">{t(mode === "login" ? "Sign in to your workspace" : "Set up your organization")}</h2>
            <p className="auth-form-subtitle">
              {t(mode === "login"
                ? "Access your institution’s procurement workspace."
                : "Create your organization and administrator account.")}
            </p>
            <div className="auth-switch" role="group" aria-label={t("Account access")}>
              <button type="button" aria-pressed={mode === "login"}
                      className={mode === "login" ? "auth-tab active" : "auth-tab"}
                      onClick={() => { setMode("login"); setErrors({}); setMessage(""); }}>
                {t("Log in")}
              </button>
              <button type="button" aria-pressed={mode === "register"}
                      className={mode === "register" ? "auth-tab active" : "auth-tab"}
                      onClick={() => { setMode("register"); setErrors({}); setMessage(""); }}>
                {t("Register")}
              </button>
            </div>
            <form className="auth-form" onSubmit={submit} noValidate>
              {mode === "register" && field("organization_name", t("Organization name"), "text", "organization")}
              {field("username", t("Username"), "text", "username")}
              {mode === "register" && field("email", t("Work email"), "email", "email")}
              {field("password", t("Password"), "password", mode === "login" ? "current-password" : "new-password")}
              {mode === "register" && field("password2", t("Confirm password"), "password", "new-password")}
              {message && <p className="err box">{t(message)}</p>}
              <button className="primary auth-submit" disabled={busy}>
                {busy ? t("Please wait…") : t(mode === "login" ? "Sign in" : "Create organization")}
                {!busy && <span aria-hidden="true">→</span>}
              </button>
            </form>
            <p className="auth-security"><span aria-hidden="true">●</span> {t("Secure, organization-specific access")}</p>
          </div>
        </section>
      </div>
    </div>
  );
}
