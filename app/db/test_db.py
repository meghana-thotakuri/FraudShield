import sys

import pandas as pd
from sqlalchemy import inspect

from app.config import DATA_DIR, DATABASE_URL
from app.db.database import init_db, SessionLocal, engine
from app.db import crud


def check_only():
    """Run after restarting: shows data saved by an earlier run."""
    init_db()
    with SessionLocal() as db:
        claims = crud.list_claims(db)
        print("Claims found in the database file:", len(claims))
        for c in claims[:5]:
            print(f"  {c.claim_number} | {c.customer_name} | "
                  f"{c.risk_level} | {c.status} | docs={len(c.documents)} "
                  f"images={len(c.images)}")


def main():
    # Imported here so that "check" mode stays fast
    from app.ml.assess import assess_claim
    from app.ocr.analyze import analyze_document
    from app.vision.analyze import analyze_image

    init_db()
    print("Database:", DATABASE_URL)
    print("Tables  :", inspect(engine).get_table_names())

    raw = pd.read_csv(DATA_DIR / "raw" / "insurance_claims.csv")
    fraud_row = raw[raw["fraud_reported"] == "Y"].iloc[0].to_dict()
    genuine_row = raw[raw["fraud_reported"] == "N"].iloc[0].to_dict()
    fraud_row.pop("fraud_reported")
    genuine_row.pop("fraud_reported")

    with SessionLocal() as db:
        print("\n=== TEST 1: insert a claim ===")
        claim = crud.create_claim(db, {
            "customer_name": "Ravi Kumar", "policy_number": "POL-482913",
            "claim_amount": 52000, "repair_amount": 45000,
            "incident_date": "2026-03-15", "incident_type": "Multi-vehicle Collision",
            "incident_description": "Rear collision at a traffic signal",
            "claim_details": fraud_row,
        })
        claim_id = claim.id
        print("Created:", claim.claim_number, "(id", claim_id, ")")

        print("\n=== TEST 2: store a real OCR result ===")
        bill = DATA_DIR / "samples" / "sample_repair_bill.png"
        doc_claim = {"policy_number": "POL-482913", "customer_name": "Ravi Kumar",
                     "claim_amount": 90000, "repair_amount": 45000}   # wrong amount on purpose
        doc_result = analyze_document(bill, doc_claim)
        doc = crud.add_document_result(db, claim_id, doc_result, file_path=str(bill))
        print("Saved document. Status:", doc.overall_status)

        print("\n=== TEST 3: store a real YOLO result ===")
        img_path = DATA_DIR / "samples" / "car.jpg"
        if not img_path.exists():
            img_path = DATA_DIR / "samples" / "blank_photo.jpg"
        img_result = analyze_image(img_path)
        img = crud.add_image_result(db, claim_id, img_result, image_path=str(img_path))
        print("Saved image. Vehicle detected:", img.vehicle_detected,
              "| Damage:", img.damage_summary)

        print("\n=== TEST 4: save fraud score, risk and SHAP explanation ===")
        assessment = assess_claim(fraud_row, doc_result, img_result)
        claim = crud.save_assessment(db, claim_id, assessment)
        print("Probability:", claim.fraud_probability, "| Risk:", claim.risk_level)

        # a second claim (genuine example) so that sorting can be tested
        claim2 = crud.create_claim(db, {
            "customer_name": "Anita Sharma", "policy_number": "POL-777001",
            "claim_amount": 8000, "claim_details": genuine_row})
        crud.save_assessment(db, claim2.id, assess_claim(genuine_row))

        print("\n=== TEST 5: retrieve a claim with its documents and images ===")
        data = crud.claim_to_dict(crud.get_claim(db, claim_id))
        print("Claim   :", data["claim_number"], "|", data["customer_name"])
        print("Risk    :", data["risk_level"], "| Flags:", data["review_flags"])
        print("Top risk factor:", data["explanation"]["risk_factors"][0])
        print("Documents:", len(data["documents"]), "| Images:", len(data["images"]))

        print("\n=== TEST 6: update a claim ===")
        updated = crud.update_claim(db, claim_id, status="Under review",
                                    incident_description="Updated by investigator")
        print("New status:", updated.status, "|", updated.incident_description)

        print("\n=== TEST 7: list claims sorted by risk (High first) ===")
        for c in crud.list_claims(db, sort_by_risk=True)[:5]:
            print(f"  {c.risk_level} | {c.fraud_probability} | {c.customer_name}")

        print("\n=== TEST 8: error handling ===")
        try:
            crud.create_claim(db, {"customer_name": "", "policy_number": ""})
        except ValueError as e:
            print("Correctly rejected:", e)
        print("Missing claim returns:", crud.get_claim(db, 999999))
        print("Update of missing claim returns:", crud.update_claim(db, 999999, status="x"))
        try:
            crud.update_claim(db, claim_id, fraud_probability=0.1)
        except ValueError as e:
            print("Correctly blocked:", e)

    print("\nDone. Now restart and run:  python -m app.db.test_db check")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        check_only()
    else:
        main()