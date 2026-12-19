import numpy as np
import pandas as pd
from xgboost import XGBClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from app.config import DATA_DIR

TARGET = "fraud_reported"

train = pd.read_csv(DATA_DIR / "processed" / "train.csv")
X, y = train.drop(columns=[TARGET]), train[TARGET].values

# Same settings as train_model.py
weight = (y == 0).sum() / (y == 1).sum()
model = XGBClassifier(
    n_estimators=200, max_depth=3, learning_rate=0.05,
    subsample=0.8, colsample_bytree=0.8,
    scale_pos_weight=weight, eval_metric="logloss", random_state=42,
)

# Each claim is scored by a model that never saw it (5-fold cross-validation)
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
proba = cross_val_predict(model, X, y, cv=cv, method="predict_proba")[:, 1]
print("Claims used:", len(y), "| real fraud rate:", f"{y.mean():.0%}")


def band_stats(med, high):
    masks = {"Low": proba < med,
             "Medium": (proba >= med) & (proba < high),
             "High": proba >= high}
    return {k: (int(m.sum()), float(y[m].mean()) if m.sum() else None)
            for k, m in masks.items()}


found = []
for min_share in (0.10, 0.07, 0.05):       # each band must hold at least this share
    for med in np.arange(0.10, 0.65, 0.05):
        for high in np.arange(med + 0.10, 0.96, 0.05):
            s = band_stats(med, high)
            if any(n < min_share * len(y) for n, _ in s.values()):
                continue
            lo, me, hi = s["Low"][1], s["Medium"][1], s["High"][1]
            if not (lo < me < hi):          # fraud rate must rise: Low < Medium < High
                continue
            found.append((min(me - lo, hi - me), round(med, 2), round(high, 2), s))
    if found:
        print(f"\n(Each band has at least {min_share:.0%} of claims)")
        break

if not found:
    print("\nNo perfect pair found. Try Medium 0.40 and High 0.70 and check results.")
else:
    found.sort(key=lambda r: r[0], reverse=True)
    print("\nTop 3 threshold pairs:\n")
    for score, med, high, s in found[:3]:
        print(f"Medium from {med}, High from {high}")
        for level in ("Low", "Medium", "High"):
            n, rate = s[level]
            print(f"   {level:<7}{n:>5} claims   fraud rate {rate:.0%}")
        print()
    best = found[0]
    print(f">>> Use these in app/config.py:  RISK_MEDIUM_MIN = {best[1]}   "
          f"RISK_HIGH_MIN = {best[2]}")