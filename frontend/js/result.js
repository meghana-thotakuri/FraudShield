const $ = id => document.getElementById(id);
const params = new URLSearchParams(window.location.search);
const claimId = parseInt(params.get("id"), 10);
const isInvestigator = params.get("role") === "investigator";

function money(field, value) {
  return /amount/.test(field) ? fmtMoney(value) : value;
}

function renderFactors(box, items, cls) {
  clear(box);
  if (!items || items.length === 0) {
    box.append(h("div", { class: "muted", text: "None" }));
    return;
  }
  items.forEach(f => {
    const value = f.value === null || f.value === undefined ? "-" : f.value;
    const impact = Number(f.impact);
    box.append(h("div", { class: "factor" },
      h("span", { text: `${prettyName(f.feature)}: ${value}` }),
      h("span", { class: cls, text: (impact > 0 ? "+" : "") + impact.toFixed(2) })));
  });
}

// Plain-English reasons (new claims) with a fallback to the technical list (old claims)
function renderReasons(box, reasons, fallbackItems, cls) {
  if (!reasons || reasons.length === 0) {
    renderFactors(box, fallbackItems, cls);
    return;
  }
  clear(box);
  reasons.forEach(r => {
    const impact = Number(r.impact);
    box.append(h("div", { class: "factor" },
      h("span", {}, r.text, r.note ? h("div", { class: "muted small", text: r.note }) : null),
      h("span", { class: cls, text: (impact > 0 ? "+" : "") + impact.toFixed(2) })));
  });
}

function renderSummary(summary) {
  $("summary-card").classList.toggle("hidden", !summary);
  $("no-summary").classList.toggle("hidden", !!summary);
  if (!summary) return;

  $("r-headline").textContent = summary.headline;
  $("r-advice").textContent = summary.advice;
  $("r-summary-note").textContent = summary.note;

  const moneyBox = $("r-money");
  clear(moneyBox);
  summary.money.forEach(row => moneyBox.append(h("div", { class: "factor" },
    h("span", { text: row.label }), h("strong", { text: row.value }))));

  const icons = { ok: "✅", warn: "⚠️", info: "ℹ️" };
  const list = $("r-checks");
  clear(list);
  summary.checks.forEach(c => list.append(h("li", {},
    h("span", { text: icons[c.status] || "•" }), h("span", { text: c.text }))));
}

function renderDocuments(docs) {
  const box = $("r-documents");
  clear(box);
  if (!docs.length) {
    box.append(h("div", { class: "muted", text: "No documents were uploaded for this claim." }));
    return;
  }
  const rows = docs.map((d, i) => {
    const f = d.extracted_fields || {};
    const found = d.error
      ? h("div", { class: "mini bad", text: d.error })
      : h("div", { class: "mini" },
          h("div", { text: `Policy number: ${f.policy_number || "not found"}` }),
          h("div", { text: `Name: ${f.customer_name || "not found"}` }),
          h("div", { text: `Claim amount: ${f.claim_amount != null ? fmtMoney(f.claim_amount) : "not found"}` }),
          h("div", { text: `Repair amount: ${f.repair_amount != null ? fmtMoney(f.repair_amount) : "not found"}` }));

    const details = (d.verification && d.verification.details) || {};
    const checks = Object.entries(details).map(([field, c]) => {
      let text = `${prettyName(field)}: ${c.status}`;
      if (c.status === "mismatch") text += ` (submitted ${money(field, c.submitted)}, document shows ${money(field, c.found)})`;
      if (c.status === "missing") text += " (not found in the document)";
      return h("div", { class: c.status === "match" ? "ok" : c.status === "mismatch" ? "bad" : "warn", text });
    });

    return h("tr", {},
      h("td", { text: `Document ${i + 1}` }),
      h("td", { text: d.overall_status }),
      h("td", {}, found),
      h("td", {}, h("div", { class: "mini" }, checks)));
  });

  box.append(h("table", {},
    h("thead", {}, h("tr", {},
      h("th", { text: "Document" }), h("th", { text: "Result" }),
      h("th", { text: "Found by OCR" }), h("th", { text: "Checks against the claim" }))),
    h("tbody", {}, rows)));
}

function renderImages(images) {
  const box = $("r-images");
  clear(box);
  if (!images.length) {
    box.append(h("div", { class: "muted", text: "No photos were uploaded for this claim." }));
    return;
  }
  images.forEach((img, i) => {
    if (img.error) {
      box.append(h("div", { class: "image-card" },
        h("div", { class: "mini bad", text: `Photo ${i + 1} could not be analysed: ${img.error}` })));
      return;
    }
    const summary = Object.entries(img.damage_summary || {}).map(([k, v]) => `${k} x${v}`).join(", ");
    box.append(h("div", { class: "image-card" },
      h("img", {
        src: `${API_BASE}/claims/${claimId}/images/${img.id}/annotated`,
        alt: `Annotated photo ${i + 1}`,
        onerror: e => { e.target.classList.add("hidden"); },
      }),
      h("div", { class: "mini" },
        h("div", { text: `Vehicle detected: ${img.vehicle_detected ? "yes" : "no full vehicle visible"}` }),
        h("div", { text: summary ? `Damage found: ${summary}` : "Damage found: none by the model" }),
        h("div", { class: "muted", text: img.damage_status || "" }))));
  });
}

function render(claim) {
  $("empty-state").classList.add("hidden");
  $("result-area").classList.remove("hidden");

  $("r-claim-number").textContent = claim.claim_number;
  $("r-customer").textContent = `${claim.customer_name} | Policy ${claim.policy_number}`;
  $("r-amount").textContent = "Claim amount: " + fmtMoney(claim.claim_amount) +
    (claim.repair_amount != null ? ` | Repair bill: ${fmtMoney(claim.repair_amount)}` : "");
  $("r-status").textContent = "Status: " + claim.status;

  const assessed = claim.risk_level !== null && claim.risk_level !== undefined;
  $("assess-box").classList.toggle("hidden", assessed);
  $("assessed-area").classList.toggle("hidden", !assessed);

  const badge = $("r-risk-badge");
  badge.className = "badge " + (assessed ? claim.risk_level : "None");
  badge.textContent = assessed ? claim.risk_level + " risk" : "Not assessed";
  $("r-probability").textContent = assessed ? fmtPercent(claim.fraud_probability) : "-";
  $("r-review").textContent = !assessed ? ""
    : claim.human_review_recommended ? "Human review recommended" : "No extra review requested by the system";

  if (assessed) {
    const ex = claim.explanation || {};
    renderSummary(ex.plain_summary);
    const sum = ex.plain_summary || {};
    renderReasons($("r-risk-factors"), sum.reasons_up, ex.risk_factors, "up");
    renderReasons($("r-protective"), sum.reasons_down, ex.protective_factors, "down");
    const t = ex.thresholds;
    $("r-thresholds").textContent = t
      ? `Risk levels: Low below ${fmtPercent(t.medium_from)}, Medium from ${fmtPercent(t.medium_from)}, High from ${fmtPercent(t.high_from)} fraud score.`
      : "";
    const flags = $("r-flags");
    clear(flags);
    const list = claim.review_flags || [];
    if (list.length === 0) flags.append(h("li", { class: "muted", text: "No review flags." }));
    list.forEach(text => flags.append(h("li", { text })));
  }

  renderDocuments(claim.documents || []);
  renderImages(claim.images || []);
}

async function loadClaim() {
  if (!claimId) return;
  try {
    hideBanner();
    render(await apiRequest(`/claims/${claimId}`));
  } catch (e) {
    $("empty-state").textContent = "Could not load this claim.";
    showBanner("error", e.message);
  }
}

async function runAssessment(button) {
  button.disabled = true;
  showBanner("info", "Running the fraud model and SHAP explanation...");
  try {
    await apiRequest(`/claims/${claimId}/assess`, { method: "POST" });
    await loadClaim();
    showBanner("success", "Assessment completed.");
  } catch (e) {
    showBanner("error", e.message);
  } finally {
    button.disabled = false;
  }
}

async function changeStatus(status, button) {
  button.disabled = true;
  try {
    await apiRequest(`/claims/${claimId}`, { method: "PATCH", json: { status } });
    await loadClaim();
    showBanner("success", `Status changed to "${status}".`);
  } catch (e) {
    showBanner("error", e.message);
  } finally {
    button.disabled = false;
  }
}

$("btn-assess").onclick = () => runAssessment($("btn-assess"));
if (isInvestigator) {
  $("investigator-panel").classList.remove("hidden");
  document.querySelectorAll("[data-status]").forEach(btn =>
    btn.onclick = () => changeStatus(btn.dataset.status, btn));
  $("btn-reassess").onclick = () => runAssessment($("btn-reassess"));
}
loadClaim();