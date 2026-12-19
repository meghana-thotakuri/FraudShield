import sys
from collections import Counter

import httpx

from app.config import BASE_DIR, DATA_DIR

BASE = "http://127.0.0.1:8000"
STATE_FILE = BASE_DIR / "data" / "last_claim.txt"
client = httpx.Client(base_url=BASE, timeout=180)


def must(response, expected, what):
    if response.status_code != expected:
        print(f"FAILED: {what} -> {response.status_code} {response.text[:400]}")
        sys.exit(1)
    return response.json()


def run():
    try:
        health = client.get("/health").json()
    except httpx.ConnectError:
        print("The backend is not running. Open another terminal and run:\n"
              "  uvicorn app.main:app")
        sys.exit(1)
    print("1. Health:", health)

    details = must(client.get("/sample-claim", params={"fraud": True}), 200,
                   "sample claim")["claim_details"]

    created = must(client.post("/claims", json={
        "customer_name": "Ravi Kumar", "policy_number": "POL-482913",
        "claim_amount": 90000, "repair_amount": 45000,
        "claim_details": details}), 201, "submit claim")
    cid = created["claim"]["id"]
    print(f"2. Claim submitted: {created['claim']['claim_number']} (id {cid})")

    bill = DATA_DIR / "samples" / "sample_repair_bill.png"
    if bill.exists():
        doc = must(client.post(f"/claims/{cid}/documents",
                               files={"file": ("bill.png", bill.read_bytes(), "image/png")}),
                   201, "upload document")
        print("3. OCR found:", doc["extracted_fields"], "| status:", doc["overall_status"])
    else:
        print("3. Skipped OCR (run python -m app.ocr.test_ocr once)")

    photo = DATA_DIR / "samples" / "car.jpg"
    if not photo.exists():
        photo = DATA_DIR / "samples" / "blank_photo.jpg"
    img = must(client.post(f"/claims/{cid}/images",
                           files={"file": (photo.name, photo.read_bytes(), "image/jpeg")}),
               201, "upload image")
    print("4. YOLO:", "vehicle" if img["vehicle_detected"] else "no full vehicle",
          "| damage:", img["damage_summary"] or "none")

    a = must(client.post(f"/claims/{cid}/assess"), 200, "assess")
    print(f"5. Assessment: probability {a['fraud_probability']} | risk {a['risk_level']}")
    for f in a["risk_factors"][:3]:
        print(f"     + {f['feature']} = {f['value']} (impact {f['impact']:+.2f})")
    for flag in a["review_flags"]:
        print("     FLAG:", flag)

    saved = must(client.get(f"/claims/{cid}"), 200, "read claim back")
    print("6. Saved in database: risk", saved["risk_level"],
          "| documents", len(saved["documents"]), "| images", len(saved["images"]))

    print("7. Checking that all three risk levels can appear (40 claims)...")
    levels = Counter()
    for i in range(40):
        d = must(client.get("/sample-claim", params={"fraud": i % 2 == 0}), 200,
                 "sample")["claim_details"]
        p = must(client.post("/predict", json={"claim_details": d}), 200, "predict")
        levels[p["risk_level"]] += 1
    print("   ", dict(levels))

    by_risk = must(client.get("/claims/by-risk"), 200, "by-risk")
    print("8. Top of the risk queue:",
          [(c["customer_name"], c["risk_level"]) for c in by_risk["claims"][:3]])
    print("9. Stats:", must(client.get("/stats"), 200, "stats"))

    STATE_FILE.write_text(str(cid))
    print(f"\nEND-TO-END OK. Claim id {cid} saved.\n"
          "Now stop the server (Ctrl + C), start it again, and run:\n"
          "  python -m app.e2e_live verify")


def verify():
    if not STATE_FILE.exists():
        print("Run  python -m app.e2e_live  first.")
        sys.exit(1)
    cid = int(STATE_FILE.read_text())
    saved = must(client.get(f"/claims/{cid}"), 200, "read claim after restart")
    ok = saved["risk_level"] is not None and len(saved["images"]) >= 1
    print(f"Claim {saved['claim_number']} after restart: risk {saved['risk_level']}, "
          f"probability {saved['fraud_probability']}, documents {len(saved['documents'])}, "
          f"images {len(saved['images'])}")
    print("PERSISTENCE OK: data survived the restart." if ok else "PERSISTENCE FAILED.")


if __name__ == "__main__":
    verify() if len(sys.argv) > 1 and sys.argv[1] == "verify" else run()