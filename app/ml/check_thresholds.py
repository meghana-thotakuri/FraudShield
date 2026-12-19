import pandas as pd

from app.config import DATA_DIR, RISK_MEDIUM_MIN, RISK_HIGH_MIN
from app.ml.predict import model
from app.ml.risk import classify_risk

test = pd.read_csv(DATA_DIR / "processed" / "test.csv")
y = test["fraud_reported"]
X = test.drop(columns=["fraud_reported"])

proba = model.predict_proba(X)[:, 1]
df = pd.DataFrame({"level": [classify_risk(p) for p in proba], "fraud": y})

print(f"Thresholds: Medium from {RISK_MEDIUM_MIN}, High from {RISK_HIGH_MIN}")
print(f"Overall real fraud rate in test data: {y.mean():.0%}\n")
print(f"{'Level':<8}{'Claims':>8}{'Real frauds':>14}{'Fraud rate':>14}")
for level in ["Low", "Medium", "High"]:
    sub = df[df["level"] == level]
    if len(sub) == 0:
        print(f"{level:<8}{0:>8}{'-':>14}{'-':>14}")
    else:
        print(f"{level:<8}{len(sub):>8}{int(sub['fraud'].sum()):>14}"
              f"{sub['fraud'].mean():>14.0%}")