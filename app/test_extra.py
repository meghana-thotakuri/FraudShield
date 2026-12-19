"""Part 13: extra tests. Run:  python -m app.test_extra"""
import io
import re
import sys
from collections import Counter

import fitz  # PyMuPDF
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.config import BASE_DIR
from app.main import app
from app.ml.input_check import REQUIRED_FIELDS

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TAG = "[E2E-TEST]"                      # test claims can be removed with app.e2e_cleanup
FRONTEND = BASE_DIR / "frontend"
RESULTS = {"passed": 0, "failed": 0}
FAILED = []


def check(name, ok, info=""):
    RESULTS["passed" if ok else "failed"] += 1
    if not ok:
        FAILED.append(name)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   -> {info}"))


# ------------------------------------------------------------ helpers
def bill_png(name, policy, repair, claim):
    try:
        font = ImageFont.truetype("arial.ttf", 32)
    except OSError:
        font = ImageFont.load_default(size=32)
    img = Image.new("RGB", (1000, 600), "white")
    draw = ImageDraw.Draw(img)
    lines = ["ABC AUTO REPAIR WORKS - REPAIR BILL", f"Customer Name: {name}",
             f"Policy Number: {policy}", f"Repair Amount: {repair:,}", f"Claim Amount: {claim:,}"]
    for i, line in enumerate(lines):
        draw.text((40, 40 + i * 70), line, fill="black", font=font)
    return img


def to_bytes(img, fmt):
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def text_pdf(name, policy, repair, claim):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), f"ABC AUTO REPAIR WORKS - REPAIR BILL\nCustomer Name: {name}\n"
                                f"Policy Number: {policy}\nRepair Amount: {repair:,}\n"
                                f"Claim Amount: {claim:,}\n", fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def scanned_pdf(png):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(20, 20, 575, 350), stream=png)   # a picture only: no real text
    data = doc.tobytes()
    doc.close()
    return data


def details_from_sample(client, fraud=False):
    row = client.get("/sample-claim", params={"fraud": fraud}).json()["claim_details"]
    return {k: row[k] for k in REQUIRED_FIELDS}


def make_claim(client, name, policy, note):
    d = details_from_sample(client)
    return client.post("/claims", json={
        "customer_name": name, "policy_number": policy,
        "claim_amount": float(d["total_claim_amount"]), "repair_amount": float(d["vehicle_claim"]),
        "incident_description": f"{TAG} {note}", "claim_details": d})


def upload_doc(client, cid, filename, data, mime):
    return client.post(f"/claims/{cid}/documents", files={"file": (filename, data, mime)})


# ------------------------------------------------------------ tests
def t_batch(client):
    probs = {"suspicious": [], "genuine": []}
    levels = {"suspicious": Counter(), "genuine": Counter()}
    bad = 0
    for label, flag in (("suspicious", True), ("genuine", False)):
        for _ in range(30):
            r = client.post("/predict", json={"claim_details": details_from_sample(client, flag)})
            if r.status_code != 200:
                bad += 1
                continue
            body = r.json()
            probs[label].append(body["fraud_probability"])
            levels[label][body["risk_level"]] += 1
    check("60 real claims scored without errors", bad == 0, f"{bad} failed")
    avg_s = sum(probs["suspicious"]) / max(len(probs["suspicious"]), 1)
    avg_g = sum(probs["genuine"]) / max(len(probs["genuine"]), 1)
    print(f"     average fraud probability: suspicious claims {avg_s:.2f}, genuine claims {avg_g:.2f}")
    print(f"     risk levels, suspicious claims: {dict(levels['suspicious'])}")
    print(f"     risk levels, genuine claims   : {dict(levels['genuine'])}")
    print("     (these claims come from the training data, so they look better than real-world results)")
    check("suspicious claims score higher on average than genuine claims", avg_s > avg_g)
    check("genuine claims produce Low risk", levels["genuine"]["Low"] > 0)
    check("suspicious claims produce High risk", levels["suspicious"]["High"] > 0)
    check("every probability is between 0 and 1",
          all(0 <= p <= 1 for v in probs.values() for p in v))


def t_documents(client):
    name, policy = "Doc Testcase", "POL-900101"
    r = make_claim(client, name, policy, "document format tests")
    check("claim for document tests created", r.status_code == 201, r.text[:200])
    if r.status_code != 201:
        return
    cid = r.json()["claim"]["id"]
    img = bill_png(name, policy, 45000, 52000)

    def read(label, resp, method):
        check(f"{label} accepted and read (201)", resp.status_code == 201, resp.text[:250])
        if resp.status_code != 201:
            return
        body = resp.json()
        f = body["extracted_fields"]
        check(f"{label}: policy number read correctly",
              re.sub(r"[^A-Z0-9]", "", str(f.get("policy_number")).upper()) == "POL900101", str(f))
        check(f"{label}: repair amount read correctly", f.get("repair_amount") == 45000.0, str(f))
        check(f"{label}: read by '{method}'", method in body["extraction_method"], body["extraction_method"])

    read("PNG bill", upload_doc(client, cid, "bill.png", to_bytes(img, "PNG"), "image/png"), "OCR")
    read("JPG bill", upload_doc(client, cid, "bill.jpg", to_bytes(img, "JPEG"), "image/jpeg"), "OCR")
    read("text PDF bill", upload_doc(client, cid, "bill.pdf", text_pdf(name, policy, 45000, 52000),
                                     "application/pdf"), "PDF text")
    read("scanned PDF bill", upload_doc(client, cid, "scan.pdf", scanned_pdf(to_bytes(img, "PNG")),
                                        "application/pdf"), "OCR")

    r = upload_doc(client, cid, "broken.pdf", b"%PDF-1.4 this is not a real pdf", "application/pdf")
    check("damaged PDF is reported, not crashed (422)", r.status_code == 422, str(r.status_code))
    r = upload_doc(client, cid, "big.png", b"\0" * (11 * 1024 * 1024), "image/png")
    check("document larger than 10 MB rejected (400)", r.status_code == 400, str(r.status_code))
    r = client.post(f"/claims/{cid}/images", files={"file": ("big.jpg", b"\0" * (11 * 1024 * 1024), "image/jpeg")})
    check("photo larger than 10 MB rejected (400)", r.status_code == 400, str(r.status_code))


def t_unsafe_text(client):
    for name, policy in (("<script>alert(1)</script>", "POL-<b>77</b>"), ("Zoë Müller-Ñandú", "POL-900202")):
        r = make_claim(client, name, policy, "special characters in the name")
        check(f"name {name!r} accepted (201)", r.status_code == 201, r.text[:200])
        if r.status_code != 201:
            continue
        cid = r.json()["claim"]["id"]
        back = client.get(f"/claims/{cid}").json()
        check("text is stored exactly as typed (never executed on the server)", back["customer_name"] == name)
        if "<script>" in name:
            first = client.post(f"/claims/{cid}/assess")
            second = client.post(f"/claims/{cid}/assess")
            check("claim with special characters can be assessed (200)", first.status_code == 200, first.text[:200])
            if first.status_code == 200 and second.status_code == 200:
                check("assessing twice gives the same probability",
                      first.json()["fraud_probability"] == second.json()["fraud_probability"])

    # Look at the website scripts line by line. Emptying a box with innerHTML = "" is safe.
    # Anything else that writes HTML is reported with its file name and line number.
    risky = []
    for js in sorted((FRONTEND / "js").glob("*.js")):
        for number, line in enumerate(js.read_text(encoding="utf-8").splitlines(), 1):
            sets_html = "innerHTML" in line and not re.search(r'innerHTML\s*=\s*(""|\'\')', line)
            other = re.search(r"insertAdjacentHTML|outerHTML|document\.write|\beval\(", line)
            if sets_html or other:
                risky.append(f"{js.name} line {number}: {line.strip()}")
    check("website scripts never insert customer text as HTML", not risky, f"check: {risky}")


with TestClient(app) as client:
    for title, fn in (("1. Batch of 60 real claims", t_batch),
                      ("2. PDF, JPG and large documents", t_documents),
                      ("3. Special characters and repeat assessment", t_unsafe_text)):
        print(f"\n[{title}]")
        try:
            fn(client)
        except Exception as e:
            check("finished without crashing", False, f"{type(e).__name__}: {e}")

print(f"\nResult: {RESULTS['passed']} passed, {RESULTS['failed']} failed")
if FAILED:
    print("Failed checks:")
    for item in FAILED:
        print("  -", item)
sys.exit(1 if RESULTS["failed"] else 0)