import json
import joblib
import pandas as pd
from app.config import BASE_DIR, DATA_DIR

MODEL_DIR = BASE_DIR / "app" / "ml" / "saved_model"
DROP_COLUMNS = ["policy_number", "incident_location", "insured_zip"]

model = joblib.load(MODEL_DIR / "xgb_fraud_model.joblib")
with open(DATA_DIR / "processed" / "feature_columns.json") as f:
    feature_columns = json.load(f)


def prepare_claim(claim: dict) -> pd.DataFrame:
    """Turn a claim into the same format used for training."""
    df = pd.DataFrame([claim])
    df = df.replace("?", "Unknown")

    if "policy_bind_date" in df.columns and "incident_date" in df.columns:
        bind = pd.to_datetime(df["policy_bind_date"], errors="coerce")
        incident = pd.to_datetime(df["incident_date"], errors="coerce")
        df["policy_age_days"] = (incident - bind).dt.days
        df = df.drop(columns=["policy_bind_date", "incident_date"])

    df = df.drop(columns=DROP_COLUMNS + ["fraud_reported"], errors="ignore")
    df = pd.get_dummies(df, dtype=int)

    # Match the exact training columns; missing ones become 0
    return df.reindex(columns=feature_columns, fill_value=0)


def predict_claim(claim: dict) -> dict:
    X = prepare_claim(claim)
    probability = float(model.predict_proba(X)[0][1])
    return {
        "fraud_probability": round(probability, 4),
        "prediction": "Potentially Fraudulent" if probability >= 0.5 else "Genuine",
    }