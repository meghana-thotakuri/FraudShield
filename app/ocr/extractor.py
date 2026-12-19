import re


def _first(patterns, text):
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def _to_amount(value):
    if value is None:
        return None
    try:
        return float(value.replace(",", ""))
    except ValueError:
        return None


AMT = r"([\d,]+(?:\.\d{1,2})?)"


def extract_fields(text: str) -> dict:
    policy = _first([
        r"policy\s*(?:no\.?|number|num|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{3,})",
    ], text)

    name = _first([
        r"(?:customer\s*name|insured\s*name|policy\s*holder(?:\s*name)?|"
        r"name\s*of\s*insured|owner\s*name)\s*[:\-]\s*([A-Za-z][A-Za-z .'\-]{2,40})",
    ], text)

    claim_amount = _first([
        r"claim(?:ed)?\s*amount[^\d\n]{0,15}" + AMT,
    ], text)

    repair_amount = _first([
        r"repair\s*(?:amount|cost|total|charges)[^\d\n]{0,15}" + AMT,
        r"(?:grand\s*total|total\s*amount|bill\s*amount)[^\d\n]{0,15}" + AMT,
    ], text)

    return {
        "policy_number": policy,
        "customer_name": name,
        "claim_amount": _to_amount(claim_amount),
        "repair_amount": _to_amount(repair_amount),
    }