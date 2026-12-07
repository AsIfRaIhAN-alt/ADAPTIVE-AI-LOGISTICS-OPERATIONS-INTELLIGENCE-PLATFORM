import { useEffect, useState } from "react";
import { api, ApiError, setToken } from "../api.js";
import Icon from "../icons.jsx";
import { useT } from "../i18n.js";

const ROLE_LABELS = {
  organization_administrator: "Organization Administrator",
  procurement_officer: "Procurement Officer",
  inventory_manager: "Inventory Manager",
  finance_department: "Finance Department",
  institution_management: "Institution Management",
};
const ROLE_ADMIN = "organization_administrator";
const EMPTY_MEMBER = { username: "", email: "", password: "", role: "procurement_officer" };

function initials(user) {
  return (user.display_name || user.username || "?").slice(0, 2).toUpperCase();
}

export default function Profile({
  user, onUserChange, theme, language, onThemeChange, onLanguageChange,
  fontFamily, onFontFamilyChange,
}) {
  const t = useT();
  const [form, setForm] = useState({
    username: user.username,
    display_name: user.display_name || "",
    avatar: user.avatar || "",
    current_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [members, setMembers] = useState([]);
  const [roleData, setRoleData] = useState(null);
  const [memberForm, setMemberForm] = useState(EMPTY_MEMBER);
  const [adminError, setAdminError] = useState("");
  const [adminNotice, setAdminNotice] = useState("");
  const [adminSaving, setAdminSaving] = useState(false);
  const [preferenceError, setPreferenceError] = useState("");
  const [preferenceSaving, setPreferenceSaving] = useState(false);

  useEffect(() => {
    setForm((current) => ({
      ...current,
      username: user.username,
      display_name: user.display_name || "",
      avatar: user.avatar || "",
    }));
  }, [user.username, user.display_name, user.avatar]);

  useEffect(() => {
    if (user.role !== ROLE_ADMIN) return;
    Promise.all([api("/auth/users/"), api("/auth/roles/permissions/")])
      .then(([userList, permissions]) => {
        setMembers(userList);
        setRoleData(permissions);
      })
      .catch((err) => setAdminError(err.message));
  }, [user.role]);

  async function saveProfile(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await api("/auth/me/", {
        method: "PATCH",
        body: form,
      });
      if (result.token) {
        setToken(result.token);
        onUserChange(result.user);
      } else {
        onUserChange(result);
      }
      setForm((current) => ({
        ...current,
        current_password: "",
        new_password: "",
        confirm_password: "",
      }));
      setNotice(t("Profile saved."));
    } catch (err) {
      setError(err instanceof ApiError ? t(err.message) : t("Could not save your profile."));
    } finally {
      setSaving(false);
    }
  }

  function chooseAvatar(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > 1_000_000) {
      setError(t("Choose a PNG, JPEG or WebP image up to 1 MB."));
      event.target.value = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setForm((current) => ({ ...current, avatar: String(reader.result) }));
      setError("");
    };
    reader.onerror = () => setError(t("This image could not be read."));
    reader.readAsDataURL(file);
  }

  async function savePreference(field, value) {
    setPreferenceSaving(true);
    setPreferenceError("");
    if (field === "theme") onThemeChange(value);
    else onLanguageChange(value);
    try {
      const updated = await api("/auth/me/", { method: "PATCH", body: { [field]: value } });
      onUserChange(updated);
    } catch (err) {
      if (field === "theme") onThemeChange(user.theme || "system");
      else onLanguageChange(user.language || "en");
      setPreferenceError(err.message);
    } finally {
      setPreferenceSaving(false);
    }
  }

  async function saveOrganizationFont(value) {
    const previousFont = fontFamily;
    setPreferenceSaving(true);
    setPreferenceError("");
    onFontFamilyChange(value);
    try {
      const saved = await api("/auth/organization/preferences/", {
        method: "PATCH",
        body: { font_family: value },
      });
      onFontFamilyChange(saved.font_family);
    } catch (err) {
      onFontFamilyChange(previousFont);
      setPreferenceError(err.message);
    } finally {
      setPreferenceSaving(false);
    }
  }

  async function saveMemberRole(member, role) {
    setAdminError("");
    setAdminNotice("");
    try {
      const updated = await api(`/auth/users/${member.id}/`, {
        method: "PATCH",
        body: { role },
      });
      setMembers((current) => current.map((entry) => entry.id === updated.id ? updated : entry));
      setAdminNotice(`Updated access for ${updated.username}.`);
    } catch (err) {
      setAdminError(err.message);
    }
  }

  async function createMember(event) {
    event.preventDefault();
    setAdminError("");
    setAdminNotice("");
    setAdminSaving(true);
    try {
      const created = await api("/auth/users/", { method: "POST", body: memberForm });
      setMembers((current) => [...current, created]);
      setMemberForm(EMPTY_MEMBER);
      setAdminNotice(`Added ${created.username} to your organization.`);
    } catch (err) {
      setAdminError(err.message);
    } finally {
      setAdminSaving(false);
    }
  }

  function togglePermission(role, permission) {
    setRoleData((current) => ({
      ...current,
      roles: current.roles.map((entry) => {
        if (entry.role !== role || role === ROLE_ADMIN) return entry;
        const permissions = entry.permissions.includes(permission)
          ? entry.permissions.filter((key) => key !== permission)
          : [...entry.permissions, permission];
        return { ...entry, permissions };
      }),
    }));
  }

  async function savePermissions() {
    setAdminError("");
    setAdminNotice("");
    setAdminSaving(true);
    try {
      const saved = await api("/auth/roles/permissions/", {
        method: "PATCH",
        body: { roles: roleData.roles.map(({ role, permissions }) => ({ role, permissions })) },
      });
      setRoleData(saved);
      setAdminNotice("Role permissions saved.");
    } catch (err) {
      setAdminError(err.message);
    } finally {
      setAdminSaving(false);
    }
  }

  return (
    <div className="profile-layout">
      <section className="card profile-card">
        <div className="profile-hero">
          {form.avatar
            ? <img className="profile-avatar-round" src={form.avatar} alt={t("Profile picture")} />
            : <span className="profile-avatar-round profile-avatar-fallback">{initials(user)}</span>}
          <strong>{user.display_name || user.username}</strong>
          <span>{t(ROLE_LABELS[user.role])}</span>
        </div>
        <div className="profile-card-heading">
          <span className="profile-heading-icon"><Icon name="user" /></span>
          <div>
            <h3>{t("Personal details")}</h3>
            <p className="muted">{t("Update your account and sign-in security.")}</p>
          </div>
        </div>
        <form className="profile-form" onSubmit={saveProfile}>
          <div className="profile-avatar-row">
            <label className="profile-upload">
              <span>{t("Profile picture")}</span>
              <input type="file" accept="image/png,image/jpeg,image/webp" onChange={chooseAvatar} />
              <small>{t("PNG, JPEG or WebP · up to 1 MB")}</small>
            </label>
            {form.avatar && <button className="outline-btn" type="button"
              onClick={() => setForm({ ...form, avatar: "" })}>{t("Remove")}</button>}
          </div>
          <div className="profile-fields">
            <label>{t("Username")}<input required minLength="3" autoComplete="username" value={form.username}
              onChange={(event) => setForm({ ...form, username: event.target.value })} /></label>
            <label>{t("Display name")}<input maxLength="120" value={form.display_name}
              onChange={(event) => setForm({ ...form, display_name: event.target.value })} placeholder={t("How your name appears")} /></label>
            <label>{t("Email")}<input value={user.email} disabled /></label>
            <label>{t("Organization")}<input value={user.organization.name} disabled /></label>
          </div>
          <div className="profile-password">
            <h4>{t("Change password")}</h4>
            <div className="profile-fields">
              <label>{t("Current password")}<input type="password" autoComplete="current-password" value={form.current_password}
                onChange={(event) => setForm({ ...form, current_password: event.target.value })} /></label>
              <label>{t("New password")}<input type="password" autoComplete="new-password" value={form.new_password}
                onChange={(event) => setForm({ ...form, new_password: event.target.value })} /></label>
              <label>{t("Confirm new password")}<input type="password" autoComplete="new-password" value={form.confirm_password}
                onChange={(event) => setForm({ ...form, confirm_password: event.target.value })} /></label>
            </div>
            <small className="muted">{t("Leave password fields empty to keep your current password.")}</small>
          </div>
          {error && <p className="err box">{error}</p>}
          {notice && <p className="ok">{notice}</p>}
          <button className="primary profile-save" type="submit" disabled={saving}>
            {saving ? t("Saving…") : t("Save profile")}
          </button>
        </form>
      </section>

      <section className="card profile-card preferences-card">
        <div className="profile-card-heading">
          <span className="profile-heading-icon preferences-icon"><Icon name="sun" /></span>
          <div>
            <h3>{t("Appearance and language")}</h3>
            <p className="muted">{t("Choose how ACE looks and the language to use.")}</p>
          </div>
        </div>
        <div className="preferences-section">
          <h4>{t("Theme")}</h4>
          <div className="theme-options">
            {[
              { key: "light", label: "Light", icon: "sun" },
              { key: "dark", label: "Dark", icon: "moon" },
              { key: "system", label: "System", icon: "monitor" },
            ].map((option) => (
              <button key={option.key} type="button"
                className={`theme-option${theme === option.key ? " selected" : ""}`}
                aria-pressed={theme === option.key} disabled={preferenceSaving}
                onClick={() => savePreference("theme", option.key)}>
                <Icon name={option.icon} size={19} />
                <span>{t(option.label)}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="preferences-section language-preference">
          <h4>{t("Language")}</h4>
          <div className="language-options" role="group" aria-label={t("Language")}>
            <button type="button" className={language === "en" ? "selected" : ""}
              aria-pressed={language === "en"} disabled={preferenceSaving}
              onClick={() => savePreference("language", "en")}>{t("English")}</button>
            <button type="button" className={language === "bn" ? "selected" : ""}
              aria-pressed={language === "bn"} disabled={preferenceSaving}
              onClick={() => savePreference("language", "bn")}>{t("Bangla")}</button>
          </div>
        </div>
        {user.role === ROLE_ADMIN && (
          <div className="preferences-section">
            <h4>{t("System font")}</h4>
            <p className="muted font-preference-description">{t("Used by everyone in your organization.")}</p>
            <div className="font-options" role="group" aria-label={t("System font")}>
              {[
                { key: "inter", label: "Inter" },
                { key: "manrope", label: "Manrope" },
                { key: "nunito_sans", label: "Nunito Sans" },
              ].map((option) => (
                <button key={option.key} type="button"
                  className={`font-option${fontFamily === option.key ? " selected" : ""}`}
                  data-font-family={option.key}
                  aria-pressed={fontFamily === option.key} disabled={preferenceSaving}
                  onClick={() => saveOrganizationFont(option.key)}>
                  <span className="font-option-sample" aria-hidden="true">Aa</span>
                  <span>{t(option.label)}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        {preferenceError && <p className="err box">{preferenceError}</p>}
      </section>

      {user.role === ROLE_ADMIN && (
        <>
          <section className="card profile-card">
            <div className="profile-card-heading">
              <span className="profile-heading-icon members-icon"><Icon name="grid" /></span>
              <div>
                <h3>{t("Organization access")}</h3>
                <p className="muted">{t("Add teammates and assign their stakeholder role.")}</p>
              </div>
            </div>
            <form className="member-create-form" onSubmit={createMember}>
              <label>{t("Username")}<input required minLength="3" autoComplete="off" value={memberForm.username}
                onChange={(event) => setMemberForm({ ...memberForm, username: event.target.value })} /></label>
              <label>{t("Email")}<input required type="email" value={memberForm.email}
                onChange={(event) => setMemberForm({ ...memberForm, email: event.target.value })} /></label>
              <label>{t("Temporary password")}<input required type="password" minLength="8" value={memberForm.password}
                onChange={(event) => setMemberForm({ ...memberForm, password: event.target.value })} /></label>
              <label>{t("Role")}<select value={memberForm.role}
                onChange={(event) => setMemberForm({ ...memberForm, role: event.target.value })}>
                {Object.entries(ROLE_LABELS).map(([role, label]) => <option key={role} value={role}>{t(label)}</option>)}
              </select></label>
              <button className="primary" type="submit" disabled={adminSaving}>{t("Add teammate")}</button>
            </form>
            <div className="member-list">
              <div className="member-list-head"><strong>{t("Team members")}</strong><span>{members.length} {t("accounts")}</span></div>
              {members.map((member) => (
                <div className="member-row" key={member.id}>
                  {member.avatar
                    ? <img className="member-avatar" src={member.avatar} alt="" />
                    : <span className="member-avatar member-avatar-fallback">{(member.display_name || member.username).slice(0, 1).toUpperCase()}</span>}
                  <div className="member-name"><strong>{member.display_name || member.username}</strong><small>{member.email}</small></div>
                  <select aria-label={`Role for ${member.username}`} value={member.role}
                    disabled={member.id === user.id}
                    onChange={(event) => saveMemberRole(member, event.target.value)}>
                    {Object.entries(ROLE_LABELS).map(([role, label]) => <option key={role} value={role}>{t(label)}</option>)}
                  </select>
                </div>
              ))}
            </div>
          </section>

          <section className="card profile-card role-permissions-card">
            <div className="profile-card-heading">
              <span className="profile-heading-icon permissions-icon"><Icon name="check" /></span>
              <div>
                <h3>{t("Role permissions")}</h3>
                <p className="muted">{t("Choose which workspace areas each role can use.")}</p>
              </div>
            </div>
            {!roleData ? <p className="muted">{t("Loading role permissions…")}</p> : (
              <>
                <div className="permission-matrix-wrap">
                  <table className="permission-matrix">
                    <thead><tr><th>{t("Role")}</th>{roleData.permission_choices.map((permission) =>
                      <th key={permission.key}>{t(permission.label)}</th>)}</tr></thead>
                    <tbody>{roleData.roles.map((entry) => (
                      <tr key={entry.role}>
                        <th>{t(entry.label)}{entry.role === ROLE_ADMIN && <small>{t("Full access")}</small>}</th>
                        {roleData.permission_choices.map((permission) => (
                          <td key={permission.key}>
                            <input type="checkbox" aria-label={`${t(entry.label)}: ${t(permission.label)}`}
                              checked={entry.permissions.includes(permission.key)}
                              disabled={entry.role === ROLE_ADMIN}
                              onChange={() => togglePermission(entry.role, permission.key)} />
                          </td>
                        ))}
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
                <div className="permissions-footer">
                  <span className="muted">{t("Administrator access is always protected.")}</span>
                  <button className="primary" type="button" onClick={savePermissions} disabled={adminSaving}>{t("Save permissions")}</button>
                </div>
              </>
            )}
          </section>
          {adminError && <p className="err box profile-admin-message">{adminError}</p>}
          {adminNotice && <p className="ok profile-admin-message">{adminNotice}</p>}
        </>
      )}
    </div>
  );
}
