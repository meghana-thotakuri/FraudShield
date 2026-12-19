import json

from fastapi import APIRouter

from app import config
from app.api.schemas import PredictRequest, check_details
from app.ml.assess import assess_claim, DISCLAIMER
from app.ml.input_check import (REQUIRED_FIELDS, NUMERIC_FIELDS, KNOWN_VALUES,
                                RANGES, sample_claim)
from app.ml.predict import predict_claim, feature_columns, MODEL_DIR
from app.ml.risk import classify_risk
from app.vision.detector import get_damage_model

router = APIRouter(tags=["ML tools"])


@router.get("/sample-claim")
def get_sample_claim(fraud: bool = False):
    """A real row from the training dataset, for testing in /docs."""
    return {"note": "This claim comes from the training dataset, so do not use it "
                    "to judge model accuracy. Copy 'claim_details' into POST /claims.",
            "required_fields": REQUIRED_FIELDS,
            "claim_details": sample_claim(fraud)}


@router.post("/predict")
def predict(req: PredictRequest):
    """Fraud probability and risk level. Nothing is saved."""
    details, warnings = check_details(req.claim_details)
    probability = predict_claim(details)["fraud_probability"]
    return {"fraud_probability": probability, "risk_level": classify_risk(probability),
            "input_warnings": warnings, "disclaimer": DISCLAIMER}


@router.post("/explain")
def explain_claim(req: PredictRequest):
    """Probability, risk level and SHAP explanation. Nothing is saved."""
    details, warnings = check_details(req.claim_details)
    return {"input_warnings": warnings, **assess_claim(details)}


@router.get("/model-info")
def model_info():
    metrics_file = MODEL_DIR / "metrics.json"
    metrics = json.loads(metrics_file.read_text()) if metrics_file.exists() else None
    damage = get_damage_model()
    return {
        "fraud_model": {"type": "XGBoost", "input_features": len(feature_columns),
                        "metrics_on_unseen_test_data": metrics},
        "risk_thresholds": {"medium_from": config.RISK_MEDIUM_MIN,
                            "high_from": config.RISK_HIGH_MIN},
        "explanations": "SHAP (TreeExplainer)",
        "document_analysis": "Tesseract OCR",
        "damage_model": {"installed": damage is not None,
                         "classes": list(damage.names.values()) if damage else None},
    }


@router.get("/form-options")
def form_options():
    """Dropdown values and number limits for the web form (from the real dataset)."""
    return {
        "categories": {k: sorted(v) for k, v in KNOWN_VALUES.items()},
        "numeric_fields": NUMERIC_FIELDS,
        "ranges": {k: list(v) for k, v in RANGES.items()},
    }