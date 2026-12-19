from app import config


def classify_risk(probability: float) -> str:
    """Turn a fraud probability into Low, Medium or High."""
    if probability >= config.RISK_HIGH_MIN:
        return "High"
    if probability >= config.RISK_MEDIUM_MIN:
        return "Medium"
    return "Low"