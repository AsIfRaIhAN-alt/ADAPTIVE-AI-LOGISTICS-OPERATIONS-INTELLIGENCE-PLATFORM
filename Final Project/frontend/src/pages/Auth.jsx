import { useState } from "react";
import { api } from "../api.js";
import { ErrorBox, Field } from "../components/ui.jsx";

export default function Auth({ onAuth }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({
    username: "", password: "", organization_name: "", email: "", display_name: "", org_type: "education",
    demo_data: true,
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const fields = error?.fields || {};

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = mode === "login"
        ? { username: form.username, password: form.password }
        : form;
      const res = await api(`/auth/${mode === "login" ? "login" : "register"}/`, { method: "POST", body });
      onAuth(res.token, res.user);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <div className="auth-side" aria-label="ACE">
        <div className="auth-glow g1" />
        <div className="auth-glow g2" />
        <div className="auth-glow g3" />
        <div className="auth-grid" />
        <div className="ace-mark">
          <span className="ace-word">ACE</span>
          <span className="ace-line" />
        </div>
      </div>
      <form className="auth-card" onSubmit={submit} noValidate>
        <div className="auth-badge">ACE</div>
        <h1>{mode === "login" ? "Log in" : "Register your organization"}</h1>
        <p className="muted">
          {mode === "login" ? "Welcome back." : "You become the organization's System Administrator."}
        </p>
        {mode === "register" && (
          <>
            <Field label="Organization name" error={fields.organization_name}>
              <input value={form.organization_name} onChange={set("organization_name")} required />
            </Field>
            <Field label="Organization type">
              <select value={form.org_type} onChange={set("org_type")}>
                <option value="education">Educational institution</option>
                <option value="retail">Retail shop / supershop</option>
                <option value="other">Other</option>
              </select>
            </Field>
            <Field label="Your name" error={fields.display_name}>
              <input value={form.display_name} onChange={set("display_name")} />
            </Field>
            <Field label="Email" error={fields.email}>
              <input type="email" value={form.email} onChange={set("email")} required />
            </Field>
          </>
        )}
        <Field label="Username" error={fields.username}>
          <input value={form.username} onChange={set("username")} autoComplete="username" required />
        </Field>
        <Field label="Password" error={fields.password}
          hint={mode === "register" ? "At least 8 characters, not common, not only numbers." : undefined}>
          <input type="password" value={form.password} onChange={set("password")}
            autoComplete={mode === "login" ? "current-password" : "new-password"} required />
        </Field>
        {mode === "register" && (
          <label className="check">
            <input type="checkbox" checked={form.demo_data} onChange={set("demo_data")} />
            Start with 3 years of sample data so you can explore every feature right away
          </label>
        )}
        {error && !Object.keys(fields).some((k) => ["username", "password", "email", "organization_name", "display_name"].includes(k)) && (
          <ErrorBox error={error} />
        )}
        <button className="btn primary block" disabled={busy}>
          {busy ? (mode === "login" ? "Logging in…" : "Creating organization and demo data…") : mode === "login" ? "Log in" : "Create organization"}
        </button>
        <p className="switch">
          {mode === "login" ? "New here?" : "Already registered?"}{" "}
          <button type="button" className="link" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(null); }}>
            {mode === "login" ? "Register an organization" : "Log in"}
          </button>
        </p>
      </form>
    </div>
  );
}
