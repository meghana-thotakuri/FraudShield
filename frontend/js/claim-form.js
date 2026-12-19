/* Builds the claim form. Dropdown values come from the backend (/form-options),
   so they always match what the model was trained on. */

const GROUPS = [
  { title: "1. Customer details", fields: [
    { name: "customer_name", label: "Customer name", type: "text", top: true },
    { name: "age", label: "Age", type: "number", step: 1 },
    { name: "insured_sex", label: "Gender", type: "select" },
    { name: "insured_education_level", label: "Education level", type: "select" },
    { name: "insured_occupation", label: "Occupation", type: "select" },
    { name: "insured_hobbies", label: "Hobbies", type: "select" },
    { name: "insured_relationship", label: "Relationship", type: "select" },
    { name: "months_as_customer", label: "Months as customer", type: "number", step: 1 },
  ]},
  { title: "2. Policy details", fields: [
    { name: "policy_number", label: "Policy number", type: "text", top: true },
    { name: "policy_bind_date", label: "Policy start date", type: "date" },
    { name: "policy_state", label: "Policy state", type: "select" },
    { name: "policy_csl", label: "Coverage limit (CSL)", type: "select" },
    { name: "policy_deductable", label: "Deductible", type: "number" },
    { name: "policy_annual_premium", label: "Annual premium", type: "number" },
    { name: "umbrella_limit", label: "Umbrella limit", type: "number" },
    { name: "capital-gains", label: "Capital gains", type: "number" },
    { name: "capital-loss", label: "Capital loss (0 or negative)", type: "number" },
  ]},
  { title: "3. Accident details", fields: [
    { name: "incident_date", label: "Accident date", type: "date" },
    { name: "incident_type", label: "Accident type", type: "select" },
    { name: "collision_type", label: "Collision type", type: "select" },
    { name: "incident_severity", label: "Severity", type: "select" },
    { name: "incident_state", label: "Accident state", type: "select" },
    { name: "incident_city", label: "Accident city", type: "select" },
    { name: "incident_hour_of_the_day", label: "Hour of the day (0-23)", type: "number", step: 1 },
    { name: "number_of_vehicles_involved", label: "Vehicles involved", type: "number", step: 1 },
    { name: "bodily_injuries", label: "Bodily injuries", type: "number", step: 1 },
    { name: "witnesses", label: "Witnesses", type: "number", step: 1 },
    { name: "authorities_contacted", label: "Authorities contacted", type: "select" },
    { name: "property_damage", label: "Property damage", type: "select" },
    { name: "police_report_available", label: "Police report available", type: "select" },
    { name: "incident_description", label: "Description (optional)", type: "textarea", top: true, optional: true, wide: true },
  ]},
  { title: "4. Vehicle details", fields: [
    { name: "auto_make", label: "Vehicle make", type: "select" },
    { name: "auto_model", label: "Vehicle model", type: "select" },
    { name: "auto_year", label: "Vehicle year", type: "number", step: 1 },
  ]},
  { title: "5. Claim amounts", fields: [
    { name: "injury_claim", label: "Injury claim", type: "number" },
    { name: "property_claim", label: "Property claim", type: "number" },
    { name: "vehicle_claim", label: "Vehicle claim", type: "number" },
    { name: "total_claim_amount", label: "Total claim (calculated)", type: "number", readonly: true },
    { name: "repair_amount", label: "Repair bill amount (optional)", type: "number", top: true, optional: true },
  ]},
];

const ALL_FIELDS = GROUPS.flatMap(g => g.fields);
const MAX_FILE_MB = 10, MAX_ROWS = 10;
const DOC_EXT = [".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".bmp"];
const IMG_EXT = [".jpg", ".jpeg", ".png", ".bmp", ".webp"];
const DOC_TYPES = ["Insurance policy document", "Repair bill / estimate",
                   "Accident / police report", "Other document"];

let formOptions = null;

function todayLocal() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/* ---------- Build the form ---------- */
function buildField(f) {
  const wrap = document.createElement("div");
  wrap.className = "field" + (f.wide ? " wide" : "");

  const label = document.createElement("label");
  label.htmlFor = "f_" + f.name;
  label.textContent = f.label;

  let input;
  if (f.type === "select") {
    input = document.createElement("select");
    input.add(new Option("Select...", ""));
    ((formOptions.categories || {})[f.name] || []).forEach(v => input.add(new Option(v, v)));
  } else if (f.type === "textarea") {
    input = document.createElement("textarea");
    input.rows = 3;
    input.maxLength = 1200;
  } else {
    input = document.createElement("input");
    input.type = f.type;
    if (f.type === "text") { input.minLength = 2; input.maxLength = 120; }
    if (f.type === "number") {
      input.step = f.step || "any";
      const range = (formOptions.ranges || {})[f.name];
      if (range) {
        if (range[0] !== null) input.min = range[0];
        if (range[1] !== null) input.max = range[1];
      }
    }
    if (f.type === "date") input.max = todayLocal();
  }
  input.id = "f_" + f.name;
  input.name = f.name;
  if (!f.optional) input.required = true;
  if (f.readonly) input.readOnly = true;

  wrap.append(label, input);
  return wrap;
}

function buildForm() {
  const root = document.getElementById("form-sections");
  root.innerHTML = "";
  GROUPS.forEach(group => {
    const section = document.createElement("section");
    section.className = "card";
    const title = document.createElement("h2");
    title.textContent = group.title;
    const grid = document.createElement("div");
    grid.className = "grid";
    group.fields.forEach(f => grid.appendChild(buildField(f)));
    section.append(title, grid);
    root.appendChild(section);
  });
  ["injury_claim", "property_claim", "vehicle_claim"].forEach(n =>
    document.getElementById("f_" + n).addEventListener("input", updateTotal));
  updateTotal();
}

function updateTotal() {
  const sum = ["injury_claim", "property_claim", "vehicle_claim"]
    .reduce((s, n) => s + (Number(document.getElementById("f_" + n).value) || 0), 0);
  document.getElementById("f_total_claim_amount").value = sum;
}

/* ---------- Sample data (real rows from the dataset) ---------- */
function setField(name, value) {
  const el = document.getElementById("f_" + name);
  if (!el || value === null || value === undefined) return;
  if (value === "?") value = "Unknown";
  el.value = String(value);
}

const SAMPLE_NAMES = ["Priya Sharma", "Arjun Reddy", "Kavya Nair", "Rahul Verma", "Sneha Iyer",
  "Vikram Singh", "Ananya Das", "Mohammed Farhan", "Divya Menon", "Suresh Babu",
  "Neha Kapoor", "Karthik Rao", "Pooja Patel", "Sanjay Gupta", "Lakshmi Narayan"];

function pick(list) { return list[Math.floor(Math.random() * list.length)]; }

async function loadSample(fraud) {
  hideBanner();
  try {
    const data = await apiRequest(`/sample-claim?fraud=${fraud}&r=${Date.now()}`);
    ALL_FIELDS.forEach(f => { if (!f.top) setField(f.name, data.claim_details[f.name]); });
    setField("customer_name", pick(SAMPLE_NAMES));
    setField("policy_number", "POL-" + (100000 + Math.floor(Math.random() * 900000)));
    const vehicle = Number(data.claim_details.vehicle_claim) || 0;
    // Demo helper: the suspicious sample gets a repair bill lower than the vehicle claim
    setField("repair_amount", fraud ? Math.round(vehicle * 0.6 / 100) * 100 : vehicle);
    updateTotal();
    showBanner("info", "Sample claim loaded (random customer and a random claim from the dataset). " +
      (fraud ? "In this suspicious sample the repair bill is lower than the vehicle claim, to demonstrate the check. "
             : "") +
      "Click 'Download matching sample bill' to get a bill that matches this form.");
  } catch (e) {
    showBanner("error", e.message);
  }
}

/* ---------- Upload rows (documents and photos, with + and x buttons) ---------- */
function currentMode() {
  return document.querySelector('input[name="doc_mode"]:checked').value;
}

function setDocMode(mode) {
  document.getElementById("doc-upload-box").classList.toggle("hidden", mode !== "upload");
  document.getElementById("doc-manual-box").classList.toggle("hidden", mode !== "manual");
  const repair = document.getElementById("f_repair_amount");
  if (repair) {
    repair.required = mode === "manual";
    document.querySelector('label[for="f_repair_amount"]').textContent =
      mode === "manual" ? "Repair bill amount (required)" : "Repair bill amount (optional)";
  }
}

function fileProblem(file, allowed) {
  const ext = "." + file.name.split(".").pop().toLowerCase();
  if (!allowed.includes(ext)) return "file type not allowed";
  if (file.size === 0) return "file is empty";
  if (file.size > MAX_FILE_MB * 1024 * 1024) return `file is larger than ${MAX_FILE_MB} MB`;
  return null;
}

function nextDocType() {
  const n = document.getElementById("doc-rows").children.length;
  return DOC_TYPES[Math.min(n, DOC_TYPES.length - 1)];
}

function addRow(kind) {
  const isDoc = kind === "doc";
  const container = document.getElementById(isDoc ? "doc-rows" : "img-rows");
  if (container.children.length >= MAX_ROWS) {
    showBanner("error", `You can add up to ${MAX_ROWS} ${isDoc ? "documents" : "photos"}.`);
    return;
  }

  const row = document.createElement("div");
  row.className = "upload-row";
  row.validFile = null;

  if (isDoc) {
    row.typeSelect = document.createElement("select");
    DOC_TYPES.forEach(t => row.typeSelect.add(new Option(t, t)));
    row.typeSelect.value = nextDocType();
    row.appendChild(row.typeSelect);
  }

  const input = document.createElement("input");
  input.type = "file";
  input.accept = (isDoc ? DOC_EXT : IMG_EXT).join(",");
  row.appendChild(input);

  const thumb = document.createElement("img");
  thumb.className = "hidden";
  thumb.alt = "Preview";
  if (!isDoc) row.appendChild(thumb);

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "remove-btn";
  remove.title = "Remove";
  remove.textContent = "✕";
  row.appendChild(remove);

  const msg = document.createElement("span");
  msg.className = "msg";
  row.appendChild(msg);

  input.addEventListener("change", () => {
    row.validFile = null;
    msg.className = "msg";
    msg.textContent = "";
    thumb.classList.add("hidden");
    const file = input.files[0];
    if (!file) return;
    const problem = fileProblem(file, isDoc ? DOC_EXT : IMG_EXT);
    if (problem) {
      input.value = "";
      msg.className = "msg bad";
      msg.textContent = `${file.name}: ${problem}`;
      return;
    }
    row.validFile = file;
    msg.textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;
    if (!isDoc) {
      thumb.src = URL.createObjectURL(file);
      thumb.classList.remove("hidden");
    }
  });

  remove.addEventListener("click", () => {
    row.remove();
    if (!isDoc && container.children.length === 0) addRow("img");   // at least one photo row
  });

  container.appendChild(row);
}

function getDocFiles() {
  return Array.from(document.getElementById("doc-rows").children)
    .filter(r => r.validFile)
    .map(r => ({ type: r.typeSelect.value, file: r.validFile }));
}

function getImageFiles() {
  return Array.from(document.getElementById("img-rows").children)
    .filter(r => r.validFile)
    .map(r => r.validFile);
}

function resetUploads() {
  document.getElementById("doc-rows").innerHTML = "";
  document.getElementById("img-rows").innerHTML = "";
  document.querySelector('input[name="doc_mode"][value="upload"]').checked = true;
  addRow("doc");
  addRow("img");
  setDocMode("upload");
}

/* ---------- Collect the data exactly as the backend expects it ---------- */
function collectPayload(mode) {
  const form = document.getElementById("claim-form");
  const details = {}, top = {};
  ALL_FIELDS.forEach(f => {
    let value = form.elements[f.name].value.trim();
    if (f.type === "number") value = value === "" ? null : Number(value);
    if (f.top) { if (value !== "" && value !== null) top[f.name] = value; }
    else details[f.name] = value;
  });

  let description = top.incident_description || "";
  if (mode === "manual") {
    const garage = document.getElementById("m_garage").value.trim();
    const notes = document.getElementById("m_notes").value.trim();
    const extra = "[No documents uploaded - details entered manually]"
      + (garage ? ` Garage: ${garage}.` : "") + (notes ? ` Notes: ${notes}` : "");
    description = description ? description + "\n" + extra : extra;
  }

  const total = details.total_claim_amount;
  return {
    customer_name: top.customer_name,
    policy_number: top.policy_number,
    claim_amount: total > 0 ? total : undefined,
    repair_amount: top.repair_amount,
    incident_description: description ? description.slice(0, 2000) : undefined,
    claim_details: details,
  };
}

/* ---------- Submit (connected to the API in Part 11) ---------- */
document.getElementById("claim-form").addEventListener("submit", async event => {
  event.preventDefault();
  hideBanner();
  const mode = currentMode();
  const docs = mode === "upload" ? getDocFiles() : [];
  const images = getImageFiles();

  if (mode === "upload" && docs.length === 0) {
    showBanner("error", "Choose at least one document, or select \"I don't have documents\" and enter the details.");
    window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }
  if (images.length === 0) {
    showBanner("error", "Please upload at least one photo of the damaged vehicle.");
    window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }

  const payload = collectPayload(mode);
  if (typeof window.onClaimReady === "function") {
    await window.onClaimReady(payload, docs, images, mode);   // added in Part 11
  } else {
    console.log("Claim payload:", payload, "documents:", docs, "images:", images);
    showBanner("info", `The form is valid. Ready to send: ${docs.length} document(s), ${images.length} photo(s). Submitting to the backend is connected in Part 11.`);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
});

document.getElementById("claim-form").addEventListener("reset", () => {
  setTimeout(() => { updateTotal(); resetUploads(); hideBanner(); }, 0);
});

document.getElementById("btn-add-doc").addEventListener("click", () => addRow("doc"));
document.getElementById("btn-add-img").addEventListener("click", () => addRow("img"));
document.querySelectorAll('input[name="doc_mode"]').forEach(r =>
  r.addEventListener("change", () => setDocMode(currentMode())));

/* ---------- Sample bill that matches the form (for OCR demo) ---------- */
function downloadSampleBill() {
  const name = document.getElementById("f_customer_name").value.trim();
  const policy = document.getElementById("f_policy_number").value.trim();
  const repair = Number(document.getElementById("f_repair_amount").value);
  const total = Number(document.getElementById("f_total_claim_amount").value);
  if (!name || !policy || !(repair >= 0) || !(total > 0)) {
    showBanner("error", "Fill the customer name, policy number and claim amounts first (or click a 'Load sample' button).");
    return;
  }
  const canvas = document.createElement("canvas");
  canvas.width = 1000; canvas.height = 600;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, 1000, 600);
  ctx.fillStyle = "#000000";
  ctx.font = "32px Arial";
  const lines = [
    "ABC AUTO REPAIR WORKS - REPAIR BILL",
    `Customer Name: ${name}`,
    `Policy Number: ${policy}`,
    `Repair Amount: ${repair.toLocaleString("en-US")}`,
    `Claim Amount: ${total.toLocaleString("en-US")}`,
  ];
  lines.forEach((line, i) => ctx.fillText(line, 40, 80 + i * 80));
  canvas.toBlob(blob => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `sample_bill_${policy}.png`;
    link.click();
    showBanner("success", "Sample bill downloaded. Upload it in the documents section (section 6).");
  }, "image/png");
}

/* ---------- Start ---------- */
async function init() {
  try {
    formOptions = await apiRequest("/form-options");
    buildForm();
    resetUploads();
    ["btn-sample-genuine", "btn-sample-fraud", "btn-submit"].forEach(id => document.getElementById(id).disabled = false);
    document.getElementById("btn-sample-genuine").onclick = () => loadSample(false);
    document.getElementById("btn-sample-fraud").onclick = () => loadSample(true);
    document.getElementById("btn-sample-bill").onclick = downloadSampleBill;
  } catch (e) {
    showBanner("error", e.message);
  }
}
init();