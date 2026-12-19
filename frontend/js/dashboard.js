const $ = id => document.getElementById(id);
let claims = [];

async function loadStats() {
  const s = await apiRequest("/stats");
  const r = s.by_risk_level || {};
  $("s-total").textContent = s.total_claims;
  $("s-high").textContent = r["High"] || 0;
  $("s-medium").textContent = r["Medium"] || 0;
  $("s-low").textContent = r["Low"] || 0;
  $("s-none").textContent = r["Not assessed"] || 0;
}

async function loadClaims() {
  const risk = $("risk-filter").value;
  const path = risk
    ? `/claims?risk_level=${risk}&sort_by_risk=true&limit=200`
    : "/claims/by-risk?limit=200";
  claims = (await apiRequest(path)).claims;
  renderTable();
}

function renderTable() {
  const query = $("search").value.trim().toLowerCase();
  const body = $("claims-body");
  clear(body);
  const rows = claims.filter(c =>
    !query || [c.claim_number, c.customer_name, c.policy_number].join(" ").toLowerCase().includes(query));

  if (rows.length === 0) {
    body.append(h("tr", {}, h("td", {
      colspan: 9, class: "empty",
      text: claims.length ? "No claims match your search." : "No claims yet. Submit one from the Submit Claim page.",
    })));
    return;
  }
  rows.forEach(c => body.append(h("tr", { class: c.risk_level ? "row-" + c.risk_level : "" },
    h("td", { text: c.claim_number }),
    h("td", { text: c.customer_name }),
    h("td", { text: c.policy_number }),
    h("td", { text: fmtMoney(c.claim_amount) }),
    h("td", {}, riskBadge(c.risk_level)),
    h("td", { text: fmtPercent(c.fraud_probability) }),
    h("td", { text: c.status }),
    h("td", { text: fmtDate(c.created_at) }),
    h("td", {}, h("a", { class: "btn secondary", href: `result.html?id=${c.id}&role=investigator`, text: "View" })))));
}

async function loadAll() {
  hideBanner();
  try {
    await Promise.all([loadStats(), loadClaims()]);
  } catch (e) {
    showBanner("error", e.message);
  }
}

$("risk-filter").addEventListener("change", loadAll);
$("btn-refresh").addEventListener("click", loadAll);
$("search").addEventListener("input", renderTable);
loadAll();