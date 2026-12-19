import json

import pandas as pd

from app.config import DATA_DIR

_raw = pd.read_csv(DATA_DIR / "raw" / "insurance_claims.csv").dropna(axis=1, how="all")

# These columns are dropped before training, so they are not model inputs
IGNORED = {"fraud_reported", "policy_number", "incident_location", "insured_zip"}
DATE_FIELDS = ["policy_bind_date", "incident_date"]

REQUIRED_FIELDS = [c for c in _raw.columns if c not in IGNORED]
NUMERIC_FIELDS = [c for c in REQUIRED_FIELDS if pd.api.types.is_numeric_dtype(_raw[c])]
CATEGORY_FIELDS = [c for c in REQUIRED_FIELDS
                   if c not in NUMERIC_FIELDS and c not in DATE_FIELDS]

# Values the model saw during training ("?" was turned into "Unknown")
KNOWN_VALUES = {}
for _col in CATEGORY_FIELDS:
    _vals = {("Unknown" if str(v) == "?" else str(v)) for v in _raw[_col].dropna().unique()}
    _vals.add("Unknown")
    KNOWN_VALUES[_col] = _vals

# Sanity limits (umbrella_limit and capital columns are left unchecked on purpose)
RANGES = {
    "age": (16, 100), "months_as_customer": (0, 1200),
    "incident_hour_of_the_day": (0, 23), "number_of_vehicles_involved": (1, 20),
    "bodily_injuries": (0, 10), "witnesses": (0, 20), "auto_year": (1950, 2030),
    "policy_deductable": (0, None), "policy_annual_premium": (0, None),
    "total_claim_amount": (0, None), "injury_claim": (0, None),
    "property_claim": (0, None), "vehicle_claim": (0, None),
}


class ClaimValidationError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


def validate_claim_details(details):
    """Return (clean_details, warnings). Raise ClaimValidationError if unusable."""
    if not isinstance(details, dict) or not details:
        raise ClaimValidationError(["claim_details must be a non-empty object."])

    clean, errors, warnings = dict(details), [], []

    # 1. Numbers
    for field in NUMERIC_FIELDS:
        value = details.get(field)
        if value is None or value == "" or isinstance(value, bool):
            errors.append(f"'{field}' is required and must be a number.")
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            errors.append(f"'{field}' must be a number, got {value!r}.")
            continue
        if number != number or number in (float("inf"), float("-inf")):
            errors.append(f"'{field}' must be a real number.")
            continue
        low, high = RANGES.get(field, (None, None))
        if (low is not None and number < low) or (high is not None and number > high):
            lo = low if low is not None else "no minimum"
            hi = high if high is not None else "no maximum"
            errors.append(f"'{field}' = {number:g} is outside the expected range ({lo} to {hi}).")
        clean[field] = value if isinstance(value, (int, float)) else number

    # 2. Dates
    parsed = {}
    for field in DATE_FIELDS:
        if field not in REQUIRED_FIELDS:
            continue
        try:
            ts = pd.to_datetime(details.get(field), errors="coerce")
        except (TypeError, ValueError):
            ts = pd.NaT
        if pd.isna(ts):
            errors.append(f"'{field}' is required as a date like 2015-01-25.")
            continue
        parsed[field] = ts
        clean[field] = ts.strftime("%Y-%m-%d")
    if len(parsed) == 2 and parsed["incident_date"] < parsed["policy_bind_date"]:
        warnings.append("incident_date is before policy_bind_date (policy age is negative).")

    # 3. Text categories
    for field in CATEGORY_FIELDS:
        if field not in details:
            clean[field] = "Unknown"
            warnings.append(f"'{field}' was not provided. It is treated as Unknown.")
            continue
        text = str(details[field]).strip() if details[field] is not None else ""
        if text in ("", "?", "None"):
            clean[field] = "Unknown"
            continue
        clean[field] = text
        if text not in KNOWN_VALUES[field]:
            warnings.append(f"'{field}' value '{text}' was not seen in the training data. "
                            "The model treats it as unfamiliar.")

    if errors:
        raise ClaimValidationError(errors)
    return clean, warnings


def sample_claim(fraud: bool = False) -> dict:
    """A real row from the dataset (without the label), for testing in /docs."""
    label = "Y" if fraud else "N"
    row = _raw[_raw["fraud_reported"] == label].sample(1)
    return json.loads(row.drop(columns=["fraud_reported"]).to_json(orient="records"))[0]