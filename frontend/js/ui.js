// Create an element safely. Text is always inserted as plain text.
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  Object.entries(props || {}).forEach(([key, value]) => {
    if (value === null || value === undefined || value === false) return;
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value);
  });
  children.flat().forEach(child => {
    if (child === null || child === undefined || child === false) return;
    el.append(child);
  });
  return el;
}

function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
}

function prettyName(text) {
  return String(text).replace(/[_-]/g, " ").replace(/^\w/, c => c.toUpperCase());
}

// The database stores UTC times without a time zone, so add "Z" before showing local time.
function fmtDate(iso) {
  if (!iso) return "-";
  const fixed = /(Z|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : iso + "Z";
  const date = new Date(fixed);
  return isNaN(date) ? "-" : date.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function riskBadge(level) {
  return h("span", { class: "badge " + (level || "None"), text: level ? level + " risk" : "Not assessed" });
}