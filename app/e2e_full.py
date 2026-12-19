"""Part 12: complete end-to-end check of FraudShield.
Run:  python -m app.e2e_full"""
import io
import re
import sys

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.config import BASE_DIR, DATA_DIR
from app.db import crud
from app.db.database import SessionLocal
from app.main import app
from app.ml.input_check import REQUIRED_FIELDS

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TAG = "[E2E-TEST]"          # marks test claims so they can be cleaned up later
FRONTEND = BASE_DIR / "frontend"
RESULTS = {"passed": 0, "failed": 0}
FAILED = []
MADE = []                   # (label, claim id, claim number, risk, probability)


def check(name, ok, info=""):
    RESULTS["passed" if ok else "failed"] += 1
    if not ok:
        FAILED.append(name)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   -> {info}"))


# ---------------------------------------------------------------- helpers
def money_int(value):
    return int(round(float(value)))


def norm_id(value):
    return re.sub(r"[^A-Z0-9]", "", str(value).upper())


def make_bill(name, policy, repair, claim):
    """Draw a repair bill image (the same layout used in the Part 4 test)."""
    try:
        font = ImageFont.truetype("arial.ttf", 32)
    except OSError:
        font = ImageFont.load_default(size=32)
    img = Image.new("RGB", (1000, 600), "white")
    draw = ImageDraw.Draw(img)
    lines = ["ABC AUTO REPAIR WORKS - REPAIR BILL", f"Customer Name: {name}",
             f"Policy Number: {policy}", f"Repair Amount: {repair:,}",
             f"Claim Amount: {claim:,}"]
    for i, line in enumerate(lines):
        draw.text((40, 40 + i * 70), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def blank_png():
    buf = io.BytesIO()
    Image.new("RGB", (600, 300), "white").save(buf, format="PNG")
    return buf.getvalue()


def photo():
    car = DATA_DIR / "samples" / "car.jpg"
    if car.exists():
        return "car.jpg", car.read_bytes(), "image/jpeg"
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), "white").save(buf, format="PNG")
    return "photo.png", buf.getvalue(), "image/png"


def pick_sample(client, fraud, min_vehicle=1000):
    """A real claim from the dataset, with exactly the fields the web form sends."""
    for _ in range(40):
        row = client.get("/sample-claim", params={"fraud": fraud}).json()["claim_details"]
        details = {k: row[k] for k in REQUIRED_FIELDS}
        if float(details["vehicle_claim"]) > min_vehicle and float(details["total_claim_amount"]) > 0:
            return details
    raise RuntimeError("Could not find a suitable sample claim.")


def mismatches(ocr):
    return [k for k, v in ocr["verification"]["details"].items() if v["status"] == "mismatch"]


def new_claim(client, name, policy, details, total, repair, note):
    r = client.post("/claims", json={
        "customer_name": name, "policy_number": policy,
        "claim_amount": total, "repair_amount": repair,
        "incident_description": f"{TAG} {note}", "claim_details": details})
    check(f"claim submitted ({name})", r.status_code == 201, r.text[:300])
    if r.status_code != 201:
        raise RuntimeError("the claim was not created")
    body = r.json()
    return body["claim"]["id"], body["claim"]["claim_number"]


def check_assessment(a):
    check("risk level is Low, Medium or High",
          a.get("risk_level") in ("Low", "Medium", "High"), str(a.get("risk_level")))
    p = a.get("fraud_probability")
    check("fraud probability is between 0 and 1",
          isinstance(p, (int, float)) and 0 <= p <= 1, str(p))
    check("SHAP reasons returned (XGBoost + SHAP ran)", len(a.get("risk_factors", [])) > 0)
    ps = a.get("plain_summary") or {}
    check("plain-English summary built",
          bool(ps.get("headline")) and len(ps.get("checks", [])) > 0)
    labels = [m["label"] for m in ps.get("money", [])]
    check("money section lists the repair bill", "Repair bill amount" in labels, str(labels))
    return ps


def read_back(client, cid, a, expect_docs, expect_images):
    r = client.get(f"/claims/{cid}")
    check("claim can be read back from the database", r.status_code == 200, r.text[:200])
    c = r.json()
    check("status is Assessed", c["status"] == "Assessed", c["status"])
    check(f"{expect_docs} document(s) linked to the claim",
          len(c["documents"]) == expect_docs, str(len(c["documents"])))
    check(f"{expect_images} photo(s) linked to the claim",
          len(c["images"]) == expect_images, str(len(c["images"])))
    saved = (c.get("explanation") or {}).get("plain_summary") or {}
    check("saved summary equals the one returned",
          saved.get("headline") == (a.get("plain_summary") or {}).get("headline"))
    check("saved risk level equals the assessed one", c["risk_level"] == a["risk_level"])
    return c


def run_claim(client, label, name, policy, details, total, repair, note,
              bill=None, blank_doc=False):
    """Submit a claim, upload documents and a photo, assess it, read it back."""
    cid, number = new_claim(client, name, policy, details, total, repair, note)
    docs_expected, ocr = 0, {}

    if bill is not None:                                   # bill = (repair on bill, claim on bill)
        docs_expected += 1
        r = client.post(f"/claims/{cid}/documents", files={
            "file": ("bill.png", make_bill(name, policy, bill[0], bill[1]), "image/png")})
        check("bill uploaded and read by OCR (201)", r.status_code == 201, r.text[:300])
        if r.status_code == 201:
            ocr = r.json()
            f = ocr["extracted_fields"]
            check("OCR read the policy number",
                  bool(f.get("policy_number")) and norm_id(f["policy_number"]) == norm_id(policy), str(f))
            check("OCR read the claim and repair amounts",
                  f.get("claim_amount") is not None and f.get("repair_amount") is not None, str(f))

    if blank_doc:
        docs_expected += 1
        r = client.post(f"/claims/{cid}/documents", files={"file": ("blank.png", blank_png(), "image/png")})
        check("unreadable document is reported, not crashed (422)", r.status_code == 422, r.text[:200])

    pname, pdata, pmime = photo()
    r = client.post(f"/claims/{cid}/images", files={"file": (pname, pdata, pmime)})
    check("photo uploaded and analysed by YOLO (201)", r.status_code == 201, r.text[:300])
    if r.status_code == 201:
        url = r.json()["annotated_image_url"]
        ra = client.get(url)
        check("annotated image can be opened",
              ra.status_code == 200 and ra.headers["content-type"].startswith("image"), str(ra.status_code))

    r = client.post(f"/claims/{cid}/assess")
    check("claim assessed by XGBoost + SHAP (200)", r.status_code == 200, r.text[:300])
    if r.status_code != 200:
        raise RuntimeError("assessment failed")
    a = r.json()
    ps = check_assessment(a)
    claim = read_back(client, cid, a, docs_expected, 1)
    print(f"     {number}: {a['risk_level']} risk, probability {a['fraud_probability']}")
    print(f"     {ps.get('headline', '')}")
    MADE.append((label, cid, number, a["risk_level"], a["fraud_probability"]))
    return {"cid": cid, "ocr": ocr, "assessment": a, "summary": ps, "claim": claim}


# ---------------------------------------------------------------- scenarios
def s_frontend(client):
    pages = {
        "index.html": ["js/api.js", "js/ui.js", "js/claim-form.js", "js/submit.js"],
        "dashboard.html": ["js/api.js", "js/ui.js", "js/dashboard.js"],
        "result.html": ["js/api.js", "js/ui.js", "js/result.js"],
    }
    r = client.get("/app/")
    check("website opens at /app/", r.status_code == 200 and "Submit an insurance claim" in r.text, str(r.status_code))

    id_pattern = re.compile(r'(?:getElementById|\$)\(\s*"([^"]+)"\s*\)')
    page_js = {"index.html": ["api.js", "ui.js", "claim-form.js", "submit.js"],
               "dashboard.html": ["api.js", "ui.js", "dashboard.js"],
               "result.html": ["api.js", "ui.js", "result.js"]}

    for page, expected in pages.items():
        path = FRONTEND / page
        if not path.exists():
            check(f"{page} exists", False, str(path))
            continue
        html = path.read_text(encoding="utf-8")
        r = client.get(f"/app/{page}")
        check(f"{page} opens", r.status_code == 200, str(r.status_code))
        scripts = re.findall(r'<script src="([^"]+)"', html)
        check(f"{page}: scripts load in the right order", scripts == expected, f"found {scripts}")
        assets = scripts + re.findall(r'<link[^>]*href="([^"]+\.css)"', html)
        missing = [a for a in assets if client.get(f"/app/{a}").status_code != 200]
        check(f"{page}: all script and style files load", not missing, str(missing))

        html_ids = set(re.findall(r'id="([^"]+)"', html))
        used = set()
        for js in page_js[page]:
            js_file = FRONTEND / "js" / js
            if js_file.exists():
                used |= set(id_pattern.findall(js_file.read_text(encoding="utf-8")))
        used = {i for i in used if not i.startswith(("f_", "progress-"))}   # built by JavaScript
        absent = sorted(used - html_ids)
        check(f"{page}: every element the JavaScript looks for exists", not absent, f"missing ids: {absent}")

    form_js = (FRONTEND / "js" / "claim-form.js").read_text(encoding="utf-8")
    form_fields = set()
    for line in form_js.splitlines():
        m = re.search(r'\{\s*name:\s*"([^"]+)"', line)
        if m and "top: true" not in line:
            form_fields.add(m.group(1))
    missing_in_form = sorted(set(REQUIRED_FIELDS) - form_fields)
    unknown_in_form = sorted(form_fields - set(REQUIRED_FIELDS))
    check("form collects every field the XGBoost model needs", not missing_in_form, f"missing: {missing_in_form}")
    check("form has no fields the model does not know", not unknown_in_form, f"unknown: {unknown_in_form}")
    submit_js = (FRONTEND / "js" / "submit.js").read_text(encoding="utf-8")
    check("submit.js connects the form to the backend", "window.onClaimReady" in submit_js)


def s_genuine(client):
    details = pick_sample(client, False)
    total, repair = money_int(details["total_claim_amount"]), money_int(details["vehicle_claim"])
    out = run_claim(client, "Genuine, matching bill", "Asha Testcase", "POL-900001", details,
                    total, repair, "genuine sample, bill matches", bill=(repair, total))
    if out["ocr"]:
        bad = mismatches(out["ocr"])
        check("no mismatch between the bill and the claim", not bad, f"mismatch in: {bad}")
        print(f"     OCR result: {out['ocr']['overall_status']}")


def s_suspicious(client):
    details = pick_sample(client, True, 5000)
    total = money_int(details["total_claim_amount"])
    repair = int(round(float(details["vehicle_claim"]) * 0.6 / 100) * 100)
    out = run_claim(client, "Suspicious, claim above bill", "Vikram Testcase", "POL-900002", details,
                    total, repair, "vehicle claim is higher than the bill", bill=(repair, total))
    warns = [c["text"] for c in out["summary"].get("checks", []) if c["status"] == "warn"]
    check("fact check warns that the vehicle claim is higher than the bill",
          any("higher than the bill" in t for t in warns), str(warns))


def s_mismatch(client):
    details = pick_sample(client, False)
    total, repair = money_int(details["total_claim_amount"]), money_int(details["vehicle_claim"])
    out = run_claim(client, "Bill does not match claim", "Meera Testcase", "POL-900003", details,
                    total, repair, "bill shows a different claim amount",
                    bill=(repair, max(int(total * 0.5), 1)))
    if out["ocr"]:
        check("OCR marks the document 'Needs review'", out["ocr"]["overall_status"] == "Needs review",
              out["ocr"]["overall_status"])
        check("claim amount is flagged as a mismatch", "claim_amount" in mismatches(out["ocr"]),
              str(mismatches(out["ocr"])))
    a = out["assessment"]
    check("review flag mentions the document mismatch",
          any("Document mismatch in claim_amount" in f for f in a["review_flags"]), str(a["review_flags"]))
    check("human review is recommended", a["human_review_recommended"] is True)


def s_manual(client):
    details = pick_sample(client, False)
    total, repair = money_int(details["total_claim_amount"]), money_int(details["vehicle_claim"])
    out = run_claim(client, "No documents (manual)", "Rohan Testcase", "POL-900004", details, total, repair,
                    "no documents uploaded - details entered manually. Garage: Test Garage")
    a = out["assessment"]
    check("review flag says no documents were provided",
          any("No supporting documents" in f for f in a["review_flags"]), str(a["review_flags"]))
    check("claim has no documents", len(out["claim"]["documents"]) == 0)


def s_unreadable(client):
    details = pick_sample(client, False)
    total, repair = money_int(details["total_claim_amount"]), money_int(details["vehicle_claim"])
    out = run_claim(client, "Unreadable document", "Divya Testcase", "POL-900005", details, total, repair,
                    "the uploaded document is blank", blank_doc=True)
    a = out["assessment"]
    check("review flag says the document could not be processed",
          any("Document could not be processed" in f for f in a["review_flags"]), str(a["review_flags"]))


def s_invalid(client):
    details = pick_sample(client, False)
    base = {"customer_name": "Test Person", "policy_number": "POL-900009",
            "claim_details": details, "incident_description": f"{TAG} invalid input checks"}

    r = client.post("/claims", json={**base, "customer_name": "A"})
    check("too-short name rejected (422)", r.status_code == 422)
    r = client.post("/claims", json={**base, "claim_details": {"age": 30}})
    check("claim with missing model fields rejected (422)",
          r.status_code == 422 and "errors" in r.json()["detail"], r.text[:200])
    bad = dict(details)
    bad["age"] = 500
    r = client.post("/claims", json={**base, "claim_details": bad})
    check("impossible age rejected (422)", r.status_code == 422)
    gap = dict(details)
    del gap["age"]
    r = client.post("/claims", json={**base, "claim_details": gap})
    check("missing number rejected (422)", r.status_code == 422)
    r = client.post("/claims", json={**base, "incident_date": "2999-01-01"})
    check("future accident date rejected (422)", r.status_code == 422)
    r = client.post("/claims", json={**base, "claim_amount": -5})
    check("negative claim amount rejected (422)", r.status_code == 422)

    r = client.post("/claims", json=base)
    check("valid claim accepted (201)", r.status_code == 201, r.text[:200])
    cid = r.json()["claim"]["id"]

    r = client.post(f"/claims/{cid}/documents", files={"file": ("notes.txt", b"hello", "text/plain")})
    check("document with wrong file type rejected (400)", r.status_code == 400)
    r = client.post(f"/claims/{cid}/documents", files={"file": ("empty.png", b"", "image/png")})
    check("empty document rejected (400)", r.status_code == 400)
    r = client.post(f"/claims/{cid}/images", files={"file": ("fake.jpg", b"not an image", "image/jpeg")})
    check("fake image rejected (400)", r.status_code == 400)
    r = client.post(f"/claims/{cid}/images", files={"file": ("empty.jpg", b"", "image/jpeg")})
    check("empty image rejected (400)", r.status_code == 400)
    r = client.get(f"/claims/{cid}/explanation")
    check("explanation before assessment gives a clear message (409)", r.status_code == 409)

    r = client.post("/claims/999999/documents", files={"file": ("b.png", blank_png(), "image/png")})
    check("document for a missing claim (404)", r.status_code == 404)
    r = client.post("/claims/999999/images", files={"file": ("b.png", blank_png(), "image/png")})
    check("photo for a missing claim (404)", r.status_code == 404)
    r = client.post("/claims/999999/assess")
    check("assessing a missing claim (404)", r.status_code == 404)
    r = client.get("/claims/999999")
    check("reading a missing claim (404)", r.status_code == 404)

    r = client.patch(f"/claims/{cid}", json={"status": "Banana"})
    check("invalid status rejected (422)", r.status_code == 422)
    r = client.patch(f"/claims/{cid}", json={"risk_level": "Low"})
    check("risk level cannot be edited (422)", r.status_code == 422)
    r = client.patch(f"/claims/{cid}", json={})
    check("empty update rejected (400)", r.status_code == 400)
    r = client.get("/claims", params={"risk_level": "Extreme"})
    check("invalid risk filter rejected (422)", r.status_code == 422)


def s_dashboard(client):
    ids = [m[1] for m in MADE]
    r = client.get("/claims", params={"limit": 200})
    listed = {c["id"] for c in r.json()["claims"]}
    check("all test claims appear in the claim list", set(ids) <= listed, str(sorted(set(ids) - listed)))

    r = client.get("/claims/by-risk", params={"limit": 200})
    rank = {"High": 3, "Medium": 2, "Low": 1, None: 0}
    ranks = [rank[c["risk_level"]] for c in r.json()["claims"]]
    check("dashboard order: High first, then Medium, then Low", ranks == sorted(ranks, reverse=True))

    for level in ("High", "Medium", "Low"):
        r = client.get("/claims", params={"risk_level": level, "limit": 200})
        check(f"filter '{level}' returns only {level} claims",
              r.status_code == 200 and all(c["risk_level"] == level for c in r.json()["claims"]))

    s = client.get("/stats").json()
    check("statistics add up to the total number of claims",
          sum(s["by_risk_level"].values()) == s["total_claims"], str(s))
    print(f"     stats: {s}")

    with SessionLocal() as db:              # a brand-new database session, not the API
        saved = []
        for label, cid, number, risk, prob in MADE:
            c = crud.get_claim(db, cid)
            saved.append(bool(c and c.risk_level == risk and c.explanation and c.status == "Assessed"))
        check("every test claim is saved in the database file with its results", all(saved), str(saved))


# ---------------------------------------------------------------- run everything
def run(title, fn, client):
    print(f"\n[{title}]")
    try:
        fn(client)
    except Exception as e:
        check("finished without crashing", False, f"{type(e).__name__}: {e}")


with TestClient(app) as client:
    print("FraudShield complete end-to-end check (this takes 1 to 3 minutes)")
    run("1. Website files and form", s_frontend, client)
    run("2. Genuine claim with a matching bill", s_genuine, client)
    run("3. Suspicious claim: claim higher than the repair bill", s_suspicious, client)
    run("4. Bill does not match the claim", s_mismatch, client)
    run("5. No documents (manual entry)", s_manual, client)
    run("6. Unreadable document", s_unreadable, client)
    run("7. Invalid inputs and errors", s_invalid, client)
    run("8. Dashboard and database", s_dashboard, client)

print("\nClaims created by this test (find them on the dashboard):")
for label, cid, number, risk, prob in MADE:
    print(f"  {number}  {label:<30} {risk:<7} {prob}")
print(f"\nResult: {RESULTS['passed']} passed, {RESULTS['failed']} failed")
if FAILED:
    print("Failed checks:")
    for name in FAILED:
        print("  -", name)
sys.exit(1 if RESULTS["failed"] else 0)