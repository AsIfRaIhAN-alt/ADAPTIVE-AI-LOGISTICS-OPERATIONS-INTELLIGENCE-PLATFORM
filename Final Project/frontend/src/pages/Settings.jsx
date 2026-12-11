import { useState } from "react";
import { api, setToken } from "../api.js";
import { Badge, Card, ErrorBox, Field, Loading, PageHeader, useApi } from "../components/ui.jsx";
import { money, shortDate } from "../format.js";

export default function Settings({ user, setUser, notify }) {
  const isAdmin = user.permissions.includes("team");
  return (
    <>
      <PageHeader title="Settings" subtitle={`${user.organization.name} · signed in as ${user.username} (${user.role_label})`} />
      <div className="grid-2">
        <Profile user={user} setUser={setUser} notify={notify} />
        <Password notify={notify} />
      </div>
      {isAdmin && (
        <>
          <div className="grid-2">
            <Organization user={user} setUser={setUser} notify={notify} />
            <Departments notify={notify} currency={user.organization.currency} />
          </div>
          <MarketSettings notify={notify} />
          <Team user={user} notify={notify} />
        </>
      )}
      <Roles />
    </>
  );
}

function Profile({ user, setUser, notify }) {
  const [f, setF] = useState({ display_name: user.display_name, email: user.email, theme: user.theme });
  const [err, setErr] = useState(null);
  const save = async (e) => {
    e.preventDefault();
    try {
      setUser(await api("/auth/me/", { method: "PATCH", body: f }));
      notify("Profile saved.");
    } catch (ex) {
      setErr(ex);
    }
  };
  return (
    <Card title="Your profile">
      <form onSubmit={save} className="stack">
        <Field label="Display name"><input value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></Field>
        <Field label="Email" error={err?.fields?.email}><input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Theme">
          <select value={f.theme} onChange={(e) => setF({ ...f, theme: e.target.value })}>
            <option value="system">Same as device</option><option value="light">Light</option><option value="dark">Dark</option>
          </select>
        </Field>
        <div className="form-actions"><button className="btn primary">Save</button></div>
      </form>
    </Card>
  );
}

function Password({ notify }) {
  const [f, setF] = useState({ current_password: "", new_password: "" });
  const [err, setErr] = useState(null);
  const save = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      const res = await api("/auth/password/", { method: "POST", body: f });
      setToken(res.token);
      setF({ current_password: "", new_password: "" });
      notify("Password changed. Other sessions were signed out.");
    } catch (ex) {
      setErr(ex);
    }
  };
  return (
    <Card title="Change password">
      <form onSubmit={save} className="stack">
        <Field label="Current password" error={err?.fields?.current_password}><input type="password" autoComplete="current-password" value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} /></Field>
        <Field label="New password" error={err?.fields?.password} hint="At least 8 characters, not common, not only numbers."><input type="password" autoComplete="new-password" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} /></Field>
        <div className="form-actions"><button className="btn primary">Change password</button></div>
      </form>
    </Card>
  );
}

function Organization({ user, setUser, notify }) {
  const o = user.organization;
  const [f, setF] = useState({ name: o.name, currency: o.currency, monthly_budget: o.monthly_budget, org_type: o.org_type });
  const [err, setErr] = useState(null);
  const save = async (e) => {
    e.preventDefault();
    try {
      const org = await api("/auth/organization/", { method: "PATCH", body: f });
      setUser({ ...user, organization: org });
      notify("Organization saved.");
    } catch (ex) {
      setErr(ex);
    }
  };
  return (
    <Card title="Organization">
      <form onSubmit={save} className="stack">
        <Field label="Name" error={err?.fields?.name}><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Type">
          <select value={f.org_type} onChange={(e) => setF({ ...f, org_type: e.target.value })}>
            <option value="education">Educational institution</option><option value="retail">Retail shop / supershop</option><option value="other">Other</option>
          </select>
        </Field>
        <div className="form-row">
          <Field label="Currency" error={err?.fields?.currency}><input value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })} /></Field>
          <Field label="Monthly purchasing budget" hint="0 = no budget" error={err?.fields?.monthly_budget}><input type="number" min="0" value={f.monthly_budget} onChange={(e) => setF({ ...f, monthly_budget: e.target.value })} /></Field>
        </div>
        <div className="form-actions"><button className="btn primary">Save</button></div>
      </form>
    </Card>
  );
}

function Departments({ notify, currency }) {
  const list = useApi("/departments/");
  const [f, setF] = useState({ name: "", monthly_budget: "" });
  const [err, setErr] = useState(null);
  const add = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      await api("/departments/", { method: "POST", body: { name: f.name, monthly_budget: f.monthly_budget || 0 } });
      setF({ name: "", monthly_budget: "" });
      list.reload();
      notify("Department added.");
    } catch (ex) {
      setErr(ex);
    }
  };
  const setBudget = async (d) => {
    const v = window.prompt(`Monthly budget for ${d.name}`, d.monthly_budget);
    if (v === null) return;
    try {
      await api(`/departments/${d.id}/`, { method: "PATCH", body: { monthly_budget: v || 0 } });
      list.reload();
    } catch (ex) {
      notify(ex.message, "danger");
    }
  };
  return (
    <Card title="Departments & budgets">
      {list.data && (
        <table className="table compact">
          <tbody>{list.data.map((d) => (
            <tr key={d.id}><td>{d.name}</td><td className="num">{Number(d.monthly_budget) ? money(d.monthly_budget, currency) : "no budget"}</td>
              <td className="num"><button className="btn ghost sm" onClick={() => setBudget(d)}>Budget</button></td></tr>
          ))}</tbody>
        </table>
      )}
      <form onSubmit={add} className="inline-form">
        <input placeholder="New department" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required />
        <input type="number" min="0" placeholder="Monthly budget" value={f.monthly_budget} onChange={(e) => setF({ ...f, monthly_budget: e.target.value })} />
        <button className="btn primary">Add</button>
      </form>
      <ErrorBox error={err} />
    </Card>
  );
}

function Team({ user, notify }) {
  const members = useApi("/auth/members/");
  const roles = useApi("/auth/roles/");
  const [f, setF] = useState({ username: "", email: "", display_name: "", role: "procurement", password: "" });
  const [err, setErr] = useState(null);
  const add = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      await api("/auth/members/", { method: "POST", body: f });
      setF({ username: "", email: "", display_name: "", role: f.role, password: "" });
      members.reload();
      notify("Team member added. Share the temporary password with them.");
    } catch (ex) {
      setErr(ex);
    }
  };
  const update = async (m, body) => {
    try {
      await api(`/auth/members/${m.id}/`, { method: "PATCH", body });
      members.reload();
      notify("Member updated.");
    } catch (ex) {
      notify(ex.message, "danger");
    }
  };
  const roleList = roles.data?.roles || [];
  const fe = err?.fields || {};
  return (
    <Card title="Team members" subtitle="Each role sees only what it needs; finance data is limited to finance, managers, department heads and administrators.">
      {members.loading && <Loading />}
      {members.data && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Member</th><th>Email</th><th>Role</th><th>Last login</th><th>Status</th><th /></tr></thead>
            <tbody>
              {members.data.map((m) => (
                <tr key={m.id}>
                  <td><strong>{m.display_name}</strong> <span className="muted small">@{m.username}</span></td>
                  <td>{m.email}</td>
                  <td>
                    <select value={m.role} disabled={m.id === user.id} title={m.id === user.id ? "You cannot change your own role" : ""}
                      onChange={(e) => update(m, { role: e.target.value })}>
                      {roleList.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
                    </select>
                  </td>
                  <td>{m.last_login ? shortDate(m.last_login) : "never"}</td>
                  <td>{m.is_active ? <Badge tone="good">active</Badge> : <Badge>disabled</Badge>}</td>
                  <td className="num">{m.id !== user.id && <button className="btn ghost sm" onClick={() => update(m, { is_active: !m.is_active })}>{m.is_active ? "Disable" : "Enable"}</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <h3>Add a member</h3>
      <form onSubmit={add} className="entry-grid">
        <Field label="Username" error={fe.username}><input value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} required /></Field>
        <Field label="Email" error={fe.email}><input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></Field>
        <Field label="Name"><input value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></Field>
        <Field label="Role"><select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{roleList.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</select></Field>
        <Field label="Temporary password" error={fe.password}><input type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required /></Field>
        <div className="entry-actions"><button className="btn primary">Add member</button></div>
      </form>
      {err && !Object.keys(fe).length && <ErrorBox error={err} />}
    </Card>
  );
}

function Roles() {
  const roles = useApi("/auth/roles/");
  if (!roles.data) return null;
  const perms = Object.entries(roles.data.permissions);
  return (
    <Card title="What each role can do">
      <div className="table-wrap">
        <table className="table compact matrix">
          <thead><tr><th>Permission</th>{roles.data.roles.map((r) => <th key={r.key} className="center">{r.label}</th>)}</tr></thead>
          <tbody>
            {perms.map(([key, label]) => (
              <tr key={key}><td>{label}</td>{roles.data.roles.map((r) => <td key={r.key} className="center">{r.permissions.includes(key) ? "✓" : ""}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function MarketSettings({ notify }) {
  const cfg = useApi("/market/settings/");
  const [key, setKey] = useState("");
  const [model, setModel] = useState("");
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  if (!cfg.data) return null;
  const c = cfg.data;
  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api("/market/settings/", { method: "POST", body: { api_key: key || undefined, model: model || undefined } });
      setKey("");
      setModel("");
      cfg.reload();
      notify("AI web search settings saved.");
    } catch (ex) {
      setErr(ex);
    } finally {
      setBusy(false);
    }
  };
  const toggle = async () => {
    await api("/market/settings/", { method: "POST", body: { enabled: !c.enabled } });
    cfg.reload();
  };
  const remove = async () => {
    if (!window.confirm("Remove the API key? Market research stops until a new key is added.")) return;
    await api("/market/settings/", { method: "DELETE" });
    cfg.reload();
  };
  return (
    <Card title="Optional: AI web search (paid)" subtitle={`Market watch uses free TCB prices. If you add an Anthropic API key, items TCB does not cover are also researched on the web every ${c.interval_days} days. Leave empty to keep everything free.`}>
      <div className="chips">
        {c.configured ? <Badge tone="good">key set {c.key_hint}</Badge> : <Badge>off · free TCB prices only</Badge>}
        {c.configured && <Badge tone={c.enabled ? "good" : "neutral"}>{c.enabled ? "agent on" : "agent paused"}</Badge>}
        <span className="muted small">Model: {c.model}</span>
        {c.from_env && <span className="muted small">(key from the ANTHROPIC_API_KEY variable)</span>}
      </div>
      <form onSubmit={save} className="entry-grid">
        <Field label={c.configured ? "Replace API key" : "Anthropic API key"} error={err?.fields?.api_key} hint="From console.anthropic.com → API keys. Stored only on this computer.">
          <input type="password" autoComplete="off" placeholder="sk-ant-…" value={key} onChange={(e) => setKey(e.target.value)} />
        </Field>
        <Field label="Model (optional)" hint="Default is fast and low-cost">
          <select value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="">Keep: {c.model}</option>
            <option value="claude-haiku-5-5">claude-haiku-5-5 (fastest, lowest cost)</option>
            <option value="claude-sonnet-5-5">claude-sonnet-5-5 (more thorough)</option>
          </select>
        </Field>
        <div className="entry-actions">
          {c.configured && <button type="button" className="btn ghost" onClick={toggle}>{c.enabled ? "Pause agent" : "Resume agent"}</button>}
          {c.configured && !c.from_env && <button type="button" className="btn ghost danger" onClick={remove}>Remove key</button>}
          <button className="btn primary" disabled={busy || (!key && !model)}>Save</button>
        </div>
      </form>
      {err && !err.fields?.api_key && <ErrorBox error={err} />}
      <p className="muted small">Each check uses a few web searches. Web search costs $10 per 1,000 searches plus model usage, so a typical check costs a few US cents. You can see your usage in the Anthropic Console.</p>
    </Card>
  );
}
