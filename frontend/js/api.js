// If the page is served by FastAPI (port 8000) use relative URLs.
// If it is opened some other way (for example VS Code Live Server), call the backend directly.
const API_BASE = window.location.port === "8000" ? "" : "http://127.0.0.1:8000";

function errorMessage(data, status) {
  if (!data) return `Request failed (${status}).`;
  const d = data.detail !== undefined ? data.detail : data;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map(e => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
  if (d && d.errors) return `${d.message}: ${d.errors.join("; ")}`;
  if (d && d.message) return d.message;
  return `Request failed (${status}).`;
}

async function apiRequest(path, { method = "GET", json = null, formData = null } = {}) {
  const options = { method, headers: {} };
  if (json) { options.headers["Content-Type"] = "application/json"; options.body = JSON.stringify(json); }
  if (formData) options.body = formData;

  let response;
  try {
    response = await fetch(API_BASE + path, options);
  } catch (e) {
    throw new Error("Cannot reach the backend. Make sure it is running (uvicorn app.main:app).");
  }
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { data = text; }
  if (!response.ok) throw new Error(errorMessage(data, response.status));
  return data;
}

function showBanner(type, message) {
  const box = document.getElementById("status-banner");
  if (!box) return;
  box.className = "banner " + type;
  box.textContent = message;
}
function hideBanner() {
  const box = document.getElementById("status-banner");
  if (box) box.className = "banner hidden";
}
function fmtMoney(value) {
  return value === null || value === undefined ? "-" : "₹" + Number(value).toLocaleString("en-IN");
}
function fmtPercent(value) {
  return value === null || value === undefined ? "-" : (Number(value) * 100).toFixed(1) + "%";
}