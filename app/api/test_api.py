import io

from fastapi.testclient import TestClient
from PIL import Image

from app.config import DATA_DIR
from app.main import app

results = {"passed": 0, "failed": 0}


def check(name, ok, info=""):
    results["passed" if ok else "failed"] += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   -> {info}"))


def png_bytes(color="white", size=(600, 300)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


with TestClient(app) as client:        # "with" starts the app (creates tables)

    print("\n[1] Health")
    r = client.get("/health")
    check("health is ok and database connected",
          r.status_code == 200 and r.json().get("database") == "connected", r.text)

    print("\n[2] Sample claims")
    fraud_details = client.get("/sample-claim", params={"fraud": True}).json()["claim_details"]
    genuine_details = client.get("/sample-claim", params={"fraud": False}).json()["claim_details"]
    check("sample claims returned", "incident_severity" in fraud_details)

    print("\n[3] Submit claims")
    r = client.post("/claims", json={
        "customer_name": "Ravi Kumar", "policy_number": "POL-482913",
        "claim_amount": 90000, "repair_amount": 45000,
        "claim_details": fraud_details})
    check("claim 1 submitted (201)", r.status_code == 201, r.text)
    if r.status_code != 201:
        raise SystemExit("Stopping: claim could not be created.")
    claim1 = r.json()["claim"]["id"]
    print("     warnings:", r.json()["input_warnings"])

    r = client.post("/claims", json={
        "customer_name": "Anita Sharma", "policy_number": "POL-777001",
        "claim_details": genuine_details})
    check("claim 2 submitted (201)", r.status_code == 201, r.text)
    claim2 = r.json()["claim"]["id"]

    print("\n[4] Invalid claims are rejected")
    r = client.post("/claims", json={"customer_name": "A", "policy_number": "POL-1",
                                     "claim_details": fraud_details})
    check("too-short name rejected (422)", r.status_code == 422)
    r = client.post("/claims", json={"customer_name": "Test User", "policy_number": "POL-123",
                                     "claim_details": {"age": 30}})
    check("missing model fields rejected (422)",
          r.status_code == 422 and "errors" in r.json()["detail"], r.text)
    r = client.post("/claims", json={"customer_name": "Test User", "policy_number": "POL-123",
                                     "incident_date": "2999-01-01",
                                     "claim_details": fraud_details})
    check("future incident date rejected (422)", r.status_code == 422)
    bad = dict(fraud_details)
    bad["age"] = 500
    r = client.post("/claims", json={"customer_name": "Test User", "policy_number": "POL-123",
                                     "claim_details": bad})
    check("impossible age rejected (422)", r.status_code == 422)

    print("\n[5] Documents (OCR)")
    bill = DATA_DIR / "samples" / "sample_repair_bill.png"
    if bill.exists():
        r = client.post(f"/claims/{claim1}/documents",
                        files={"file": ("bill.png", bill.read_bytes(), "image/png")})
        check("repair bill uploaded and read (201)", r.status_code == 201, r.text)
        if r.status_code == 201:
            body = r.json()
            print("     OCR fields:", body["extracted_fields"])
            check("claim amount mismatch detected",
                  body["verification"]["details"].get("claim_amount", {}).get("status") == "mismatch")
    else:
        print("  SKIPPED: run  python -m app.ocr.test_ocr  once to create the sample bill.")
    r = client.post(f"/claims/{claim1}/documents",
                    files={"file": ("notes.txt", b"hello", "text/plain")})
    check("wrong file type rejected (400)", r.status_code == 400, r.text)
    r = client.post(f"/claims/{claim1}/documents",
                    files={"file": ("blank.png", png_bytes(), "image/png")})
    check("unreadable document reported (422)", r.status_code == 422, r.text)
    r = client.post("/claims/999999/documents",
                    files={"file": ("bill.png", png_bytes(), "image/png")})
    check("document for missing claim (404)", r.status_code == 404)

    print("\n[6] Images (YOLO)")
    car = DATA_DIR / "samples" / "car.jpg"
    if car.exists():
        name, data, mime = "car.jpg", car.read_bytes(), "image/jpeg"
    else:
        name, data, mime = "photo.png", png_bytes(size=(640, 480)), "image/png"
    r = client.post(f"/claims/{claim1}/images", files={"file": (name, data, mime)})
    check("image uploaded and analysed (201)", r.status_code == 201, r.text)
    annotated_url = None
    if r.status_code == 201:
        print("     vehicle:", r.json()["vehicle_detected"], "| damage:", r.json()["damage_summary"])
        annotated_url = r.json()["annotated_image_url"]
    r = client.post(f"/claims/{claim1}/images",
                    files={"file": ("fake.jpg", b"not an image", "image/jpeg")})
    check("fake image rejected (400)", r.status_code == 400, r.text)

    print("\n[7] Assess")
    r = client.get(f"/claims/{claim2}/explanation")
    check("explanation before assessment (409)", r.status_code == 409)
    r = client.post(f"/claims/{claim1}/assess")
    check("claim 1 assessed (200)", r.status_code == 200, r.text)
    if r.status_code == 200:
        a = r.json()
        print("     probability:", a["fraud_probability"], "| risk:", a["risk_level"])
        print("     flags:", a["review_flags"])
        check("risk level is valid", a["risk_level"] in ("Low", "Medium", "High"))
        check("SHAP risk factors returned", len(a["risk_factors"]) > 0)
    r = client.post(f"/claims/{claim2}/assess")
    check("claim 2 assessed (200)", r.status_code == 200, r.text)

    print("\n[8] Read back")
    r = client.get(f"/claims/{claim1}")
    check("claim details returned", r.status_code == 200 and r.json()["risk_level"] is not None)
    check("documents and images are linked to the claim",
          len(r.json()["documents"]) >= 1 and len(r.json()["images"]) >= 1)
    r = client.get(f"/claims/{claim1}/explanation")
    check("saved explanation returned", r.status_code == 200 and "explanation" in r.json())
    if annotated_url:
        r = client.get(annotated_url)
        check("annotated image returned", r.status_code == 200 and
              r.headers["content-type"].startswith("image"))
    r = client.get("/claims/999999")
    check("missing claim (404)", r.status_code == 404)

    print("\n[9] Lists and statistics")
    r = client.get("/claims/by-risk")
    rank = {"High": 3, "Medium": 2, "Low": 1, None: 0}
    ranks = [rank[c["risk_level"]] for c in r.json()["claims"]]
    check("claims sorted High to Low", r.status_code == 200 and ranks == sorted(ranks, reverse=True))
    r = client.get("/claims", params={"risk_level": "High"})
    check("filter by High works",
          r.status_code == 200 and all(c["risk_level"] == "High" for c in r.json()["claims"]))
    r = client.get("/claims", params={"risk_level": "Extreme"})
    check("invalid risk filter rejected (422)", r.status_code == 422)
    r = client.get("/stats")
    check("statistics returned", r.status_code == 200 and r.json()["total_claims"] >= 2)
    print("     stats:", r.json())

    print("\n[10] Update")
    r = client.patch(f"/claims/{claim1}", json={"status": "Under review"})
    check("status updated", r.status_code == 200 and r.json()["claim"]["status"] == "Under review", r.text)
    r = client.patch(f"/claims/{claim1}", json={"status": "Banana"})
    check("invalid status rejected (422)", r.status_code == 422)
    r = client.patch(f"/claims/{claim1}", json={"risk_level": "Low"})
    check("risk_level cannot be edited (422)", r.status_code == 422)

    print("\n[11] ML tools")
    r = client.post("/predict", json={"claim_details": genuine_details})
    check("/predict works", r.status_code == 200 and "risk_level" in r.json(), r.text)
    r = client.post("/explain", json={"claim_details": genuine_details})
    check("/explain works", r.status_code == 200 and "risk_factors" in r.json(), r.text)
    r = client.get("/model-info")
    check("/model-info works", r.status_code == 200, r.text)
    print("     model info:", r.json())

print(f"\nResult: {results['passed']} passed, {results['failed']} failed")