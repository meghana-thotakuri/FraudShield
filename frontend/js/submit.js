/* Sends the claim, documents and photos to the backend, step by step. */

function newProgress() {
  let card = document.getElementById("progress-card");
  if (!card) {
    card = h("section", { class: "card", id: "progress-card" },
      h("h2", { text: "Processing your claim" }),
      h("ul", { class: "progress-list", id: "progress-list" }));
    document.getElementById("claim-form").before(card);
  }
  clear(document.getElementById("progress-list"));
  return card;
}

function addStep(text) {
  const icon = h("span", { class: "icon", text: "⏳" });
  const label = h("span", { text });
  const li = h("li", { class: "step" }, icon, label);
  document.getElementById("progress-list").appendChild(li);
  return {
    done(msg) { li.className = "step done"; icon.textContent = "✅"; if (msg) label.textContent = msg; },
    warn(msg) { li.className = "step warn"; icon.textContent = "⚠️"; label.textContent = msg; },
    fail(msg) { li.className = "step fail"; icon.textContent = "❌"; label.textContent = msg; },
  };
}

window.onClaimReady = async function (payload, docs, images, mode) {
  const submitBtn = document.getElementById("btn-submit");
  submitBtn.disabled = true;
  const card = newProgress();
  window.scrollTo({ top: 0, behavior: "smooth" });
  let problems = 0;
  let claimId = null;

  // 1. Save the claim
  const step1 = addStep("Saving the claim...");
  try {
    const created = await apiRequest("/claims", { method: "POST", json: payload });
    claimId = created.claim.id;
    step1.done(`Claim saved (${created.claim.claim_number})`);
    if (created.input_warnings && created.input_warnings.length) {
      addStep("").warn("Notice: " + created.input_warnings.join(" "));
    }
  } catch (e) {
    step1.fail(e.message);
    showBanner("error", "The claim was not saved: " + e.message);
    submitBtn.disabled = false;
    return;
  }

  // 2. Documents -> OCR
  if (docs.length === 0) {
    addStep("Documents: none uploaded (details entered manually)").done();
  }
  for (const item of docs) {
    const step = addStep(`Reading ${item.type}: ${item.file.name} ...`);
    const data = new FormData();
    data.append("file", item.file);
    try {
      const r = await apiRequest(`/claims/${claimId}/documents`, { method: "POST", formData: data });
      step.done(`${item.type}: read by OCR (${r.overall_status})`);
    } catch (e) {
      problems++;
      step.warn(`${item.file.name}: ${e.message}`);
    }
  }

  // 3. Photos -> YOLO
  for (const file of images) {
    const step = addStep(`Analysing photo: ${file.name} ...`);
    const data = new FormData();
    data.append("file", file);
    try {
      const r = await apiRequest(`/claims/${claimId}/images`, { method: "POST", formData: data });
      const found = Object.entries(r.damage_summary || {}).map(([k, v]) => `${k} x${v}`).join(", ");
      step.done(`${file.name}: ${r.vehicle_detected ? "vehicle found" : "no full vehicle visible"}, ` +
                `damage: ${found || "none found by the model"}`);
    } catch (e) {
      problems++;
      step.warn(`${file.name}: ${e.message}`);
    }
  }

  // 4. Fraud model + SHAP + risk level
  const step4 = addStep("Running the fraud model and SHAP explanation (the first run can take a few seconds)...");
  try {
    const a = await apiRequest(`/claims/${claimId}/assess`, { method: "POST" });
    step4.done(`Risk assessed: ${a.risk_level} (fraud probability ${fmtPercent(a.fraud_probability)})`);
  } catch (e) {
    problems++;
    step4.fail("Assessment failed: " + e.message);
  }

  const resultUrl = `result.html?id=${claimId}`;
  card.append(h("a", { class: "btn", href: resultUrl, text: "View result" }), " ",
              h("a", { class: "btn secondary", href: "index.html", text: "Submit another claim" }));

  if (problems === 0) {
    showBanner("success", "Claim processed. Opening the result...");
    setTimeout(() => { window.location.href = resultUrl; }, 1200);
  } else {
    showBanner("info", `The claim was saved, but ${problems} step(s) had problems (see above). ` +
                       "You can still open the result.");
  }
};