import pandas as pd

from app.config import DATA_DIR
from app.ml.predict import model
from app.ml.risk import classify_risk
from app.ml.assess import assess_features, assess_claim
from app.ocr.analyze import analyze_document


def show(r):
    print(f"  Probability: {r['fraud_probability']} | Risk level: {r['risk_level']}")
    for f in r["risk_factors"][:3]:
        print(f"   + {f['feature']} = {f['value']}  (impact {f['impact']:+.2f})")
    for f in r["protective_factors"][:2]:
        print(f"   - {f['feature']} = {f['value']}  (impact {f['impact']:+.2f})")
    for flag in r["review_flags"]:
        print("   FLAG:", flag)


# ---------- TEST 1: all three risk levels, using unseen test claims ----------
test = pd.read_csv(DATA_DIR / "processed" / "test.csv")
y = test["fraud_reported"]
X = test.drop(columns=["fraud_reported"])
proba = model.predict_proba(X)[:, 1]
levels = [classify_risk(p) for p in proba]

print("=== TEST 1: Low, Medium and High risk examples ===")
for level in ["Low", "Medium", "High"]:
    idx = sorted([i for i, l in enumerate(levels) if l == level], key=lambda i: proba[i])
    if not idx:
        print(f"\n{level}: no test claim falls in this band (adjust thresholds).")
        continue
    i = idx[len(idx) // 2]
    print(f"\n{level} example (real label: {'FRAUD' if y.iloc[i] == 1 else 'genuine'})")
    show(assess_features(X.iloc[[i]]))

# ---------- TEST 2: a raw claim plus a document check ----------
print("\n=== TEST 2: raw claim + document mismatch flag ===")
raw = pd.read_csv(DATA_DIR / "raw" / "insurance_claims.csv")
claim = raw[raw["fraud_reported"] == "Y"].iloc[0].to_dict()

doc_result = None
bill = DATA_DIR / "samples" / "sample_repair_bill.png"
if bill.exists():
    doc_claim = {"policy_number": "POL-482913", "customer_name": "Ravi Kumar",
                 "claim_amount": 90000, "repair_amount": 45000}
    doc_result = analyze_document(bill, doc_claim)
else:
    print("  (sample bill not found, skipping the document part)")
show(assess_claim(claim, document_result=doc_result))

# ---------- TEST 3: empty input ----------
print("\n=== TEST 3: empty claim (expect error) ===")
try:
    assess_claim({})
except ValueError as e:
    print("Correctly rejected:", e)