from app import config
from app.ml.predict import model, prepare_claim
from app.ml.risk import classify_risk
from app.ml.explain import explain

DISCLAIMER = ("This is a risk score from a statistical model. It is not proof of "
              "fraud. SHAP only explains what influenced the score. A human must "
              "review the claim before any decision.")


def _document_flags(doc):
    if doc is None:
        return []
    if not doc.get("success"):
        return ["Document could not be processed: " + doc.get("error", "unknown error")]
    ver = doc["verification"]
    flags = []
    if ver["overall"] == "Needs review":
        for field, d in ver["details"].items():
            if d["status"] == "mismatch":
                flags.append(f"Document mismatch in {field}: submitted "
                             f"{d['submitted']}, document shows {d['found']}")
    elif ver["overall"] in ("Partially verified", "Insufficient information"):
        flags.append(f"Document check result: {ver['overall']}")
    return flags


def _image_flags(img):
    if img is None:
        return []
    if not img.get("success"):
        return ["Image could not be processed: " + img.get("error", "unknown error")]
    flags = []
    if img.get("damage_model_available"):
        if img["damages"]:
            summary = ", ".join(f"{k} x{v}" for k, v in img["damage_summary"].items())
            flags.append(f"Damage detected in image: {summary}")
        else:
            flags.append("The model found no damage in the image. "
                         "Check the photo manually.")
    if not img.get("vehicle_detected"):
        flags.append("No full vehicle visible in the image.")
    return flags


def assess_features(X, document_result=None, image_result=None) -> dict:
    """Assess one claim that is already in model format (1-row DataFrame)."""
    probability = float(model.predict_proba(X)[0][1])
    level = classify_risk(probability)
    explanation = explain(X)
    flags = _document_flags(document_result) + _image_flags(image_result)

    return {
        "fraud_probability": round(probability, 4),
        "risk_level": level,
        "risk_factors": explanation["risk_factors"],
        "protective_factors": explanation["protective_factors"],
        "review_flags": flags,
        "human_review_recommended": level != "Low" or len(flags) > 0,
        "thresholds": {"medium_from": config.RISK_MEDIUM_MIN,
                       "high_from": config.RISK_HIGH_MIN},
        "disclaimer": DISCLAIMER,
    }


def assess_claim(claim: dict, document_result=None, image_result=None) -> dict:
    """Assess a raw claim (a dictionary of claim details)."""
    if not isinstance(claim, dict) or len(claim) == 0:
        raise ValueError("Claim details are empty.")
    X = prepare_claim(claim)
    return assess_features(X, document_result, image_result)