import re
from difflib import SequenceMatcher

FIELDS = ["policy_number", "customer_name", "claim_amount", "repair_amount"]
AMOUNT_TOLERANCE = 0.05   # allow 5% difference (OCR can misread digits)


def _norm_id(v):
    return re.sub(r"[^A-Za-z0-9]", "", str(v)).upper()


def _norm_name(v):
    return " ".join(re.sub(r"[^a-z ]", " ", str(v).lower()).split())


def _compare(field, submitted, found):
    if field == "policy_number":
        return _norm_id(submitted) == _norm_id(found), ""
    if field == "customer_name":
        ratio = SequenceMatcher(None, _norm_name(submitted), _norm_name(found)).ratio()
        return ratio >= 0.8, f"similarity {ratio:.2f}"
    # amounts
    submitted, found = float(submitted), float(found)
    if submitted == 0:
        return found == 0, ""
    diff = abs(submitted - found) / submitted
    return diff <= AMOUNT_TOLERANCE, f"difference {diff:.1%}"


def verify_documents(claim: dict, extracted: dict) -> dict:
    details = {}
    for field in FIELDS:
        submitted = claim.get(field)
        if submitted is None:
            continue                       # not submitted, nothing to compare
        found = extracted.get(field)
        if found is None:
            details[field] = {"status": "missing", "submitted": submitted,
                              "found": None,
                              "note": "Not found in document (may be unreadable)."}
            continue
        ok, note = _compare(field, submitted, found)
        details[field] = {"status": "match" if ok else "mismatch",
                          "submitted": submitted, "found": found, "note": note}

    statuses = [d["status"] for d in details.values()]
    if not statuses or all(s == "missing" for s in statuses):
        overall = "Insufficient information"
    elif "mismatch" in statuses:
        overall = "Needs review"
    elif "missing" in statuses:
        overall = "Partially verified"
    else:
        overall = "Verified"

    return {
        "overall": overall,
        "details": details,
        "disclaimer": "A mismatch means the claim needs a human review. "
                      "It is not proof of fraud.",
    }