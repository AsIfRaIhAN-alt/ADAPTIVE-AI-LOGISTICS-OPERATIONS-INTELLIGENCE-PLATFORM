// Small API client: adds the token, turns error responses into readable messages.
const TOKEN_KEY = "ace_token";

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable: the session lasts until reload */
  }
}

export class ApiError extends Error {
  constructor(message, status, fields) {
    super(message);
    this.status = status;
    this.fields = fields || {};
  }
}

function flatten(body) {
  if (!body || typeof body !== "object") return "Something went wrong.";
  if (body.detail) return String(body.detail);
  const parts = [];
  for (const [key, value] of Object.entries(body)) {
    const text = Array.isArray(value) ? value.join(" ") : typeof value === "object" ? JSON.stringify(value) : value;
    parts.push(key === "non_field_errors" ? text : `${key.replace(/_/g, " ")}: ${text}`);
  }
  return parts.join(" ") || "Something went wrong.";
}

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

export async function api(path, { method = "GET", body, form, raw } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Token ${token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(`/api${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError("Cannot reach the server. Is the backend running (python manage.py runserver)?", 0);
  }
  if (res.status === 401 && token) onUnauthorized();
  if (raw) {
    if (!res.ok) throw new ApiError(`Request failed (${res.status}).`, res.status);
    return res;
  }
  if (res.status === 204) return null;
  let data = null;
  const text = await res.text();
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    if (data === null && res.status >= 500) {
      throw new ApiError("The server had an error. Check the backend terminal for details.", res.status);
    }
    throw new ApiError(flatten(data), res.status, data && typeof data === "object" ? data : {});
  }
  return data;
}

export async function download(path, filename) {
  const res = await api(path, { raw: true });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
