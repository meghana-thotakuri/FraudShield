from functools import lru_cache

import numpy as np
import pandas as pd
import shap

from app.config import DATA_DIR
from app.ml.predict import model

# Names of the original text columns (used to show readable labels)
_raw = pd.read_csv(DATA_DIR / "raw" / "insurance_claims.csv")
CATEGORICAL = list(_raw.select_dtypes(include="object").columns)


@lru_cache(maxsize=1)
def get_explainer():
    return shap.TreeExplainer(model)


def _clean(value):
    """Convert numpy values to normal Python values (safe for JSON)."""
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and value != value:   # NaN
        return None
    return value


def _describe(column, value):
    """Return (feature name, shown value, is_one_hot)."""
    for cat in CATEGORICAL:
        if column.startswith(cat + "_"):
            return cat, column[len(cat) + 1:], True
    return column, _clean(value), False


def explain(X: pd.DataFrame, top_risk=5, top_protective=3) -> dict:
    """Explain one prepared claim (a DataFrame with exactly 1 row)."""
    values = get_explainer().shap_values(X)
    if isinstance(values, list):
        values = values[-1]
    values = np.asarray(values)
    if values.ndim == 3:
        values = values[:, :, -1]
    row = values[0]

    items = []
    for column, impact in zip(X.columns, row):
        raw_value = X.iloc[0][column]
        name, shown, one_hot = _describe(column, raw_value)
        if one_hot and raw_value == 0:
            continue          # skip "this category is NOT present" columns
        items.append({
            "feature": name,
            "value": shown,
            "impact": round(float(impact), 3),
            "direction": "increases risk" if impact > 0 else "decreases risk",
        })

    items.sort(key=lambda r: abs(r["impact"]), reverse=True)
    risk = [i for i in items if i["impact"] > 0][:top_risk]
    protective = [i for i in items if i["impact"] < 0][:top_protective]
    return {"risk_factors": risk, "protective_factors": protective}