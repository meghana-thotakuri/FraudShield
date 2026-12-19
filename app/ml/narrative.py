from datetime import datetime

LABELS = {
    "incident_severity": "Accident severity",
    "insured_hobbies": "Customer's hobby",
    "insured_occupation": "Customer's occupation",
    "insured_sex": "Customer's gender",
    "insured_education_level": "Customer's education level",
    "insured_relationship": "Customer's relationship status",
    "age": "Customer's age",
    "policy_age_days": "Days the policy was active before the accident",
    "months_as_customer": "Months as a customer",
    "total_claim_amount": "Total claim amount",
    "vehicle_claim": "Vehicle damage claim",
    "property_claim": "Property damage claim",
    "injury_claim": "Injury claim",
    "policy_annual_premium": "Annual premium",
    "policy_deductable": "Policy deductible",
    "policy_csl": "Coverage limit (CSL)",
    "policy_state": "Policy state",
    "collision_type": "Collision type",
    "incident_type": "Accident type",
    "incident_state": "Accident state",
    "incident_city": "Accident city",
    "incident_hour_of_the_day": "Hour of the accident",
    "authorities_contacted": "Authorities contacted",
    "property_damage": "Property damage reported",
    "police_report_available": "Police report available",
    "number_of_vehicles_involved": "Vehicles involved",
    "witnesses": "Witnesses",
    "bodily_injuries": "Bodily injuries",
    "auto_make": "Vehicle make",
    "auto_model": "Vehicle model",
    "auto_year": "Vehicle year",
    "capital-gains": "Capital gains",
    "capital-loss": "Capital loss",
    "umbrella_limit": "Umbrella limit",
}
SENSITIVE = {"insured_hobbies", "insured_occupation", "insured_sex",
             "insured_education_level", "insured_relationship", "age"}
MONEY = {"total_claim_amount", "vehicle_claim", "property_claim", "injury_claim",
         "policy_annual_premium", "policy_deductable", "capital-gains",
         "capital-loss", "umbrella_limit"}
ADVICE = {
    "High": "Review this claim carefully before any payment, starting with the warnings below.",
    "Medium": "Check the warnings below before approving this claim.",
    "Low": "The claim looks routine. Process it normally unless a warning below needs attention.",
}


def _num(value):
    try:
        if value is None or value == "" or isinstance(value, bool):
            return None
        number = float(value)
        return number if number == number else None
    except (TypeError, ValueError):
        return None


def _money(value):
    return f"₹{value:,.0f}"


def _date(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d")
    except ValueError:
        return None


def _parse_csl(value):
    """'250/500' means 250,000 per person and 500,000 per accident."""
    try:
        per_person, per_accident = str(value).split("/")
        return float(per_person) * 1000, float(per_accident) * 1000
    except (ValueError, TypeError):
        return None, None


def _fmt_value(feature, value):
    if value is None:
        return "not provided"
    if isinstance(value, (int, float)):
        if feature in MONEY:
            return _money(value)
        if feature == "policy_age_days":
            return f"{value:,.0f} days"
        if float(value).is_integer():
            return str(int(value))
    return str(value)


def _strength(impact):
    a = abs(impact)
    return "strongly" if a >= 0.5 else "moderately" if a >= 0.15 else "slightly"


def _reason(item, up):
    feature = item["feature"]
    label = LABELS.get(feature, feature.replace("_", " ").replace("-", " ").capitalize())
    value = _fmt_value(feature, item["value"])
    verb = "raised" if up else "lowered"
    out = {"label": label, "value": value, "impact": item["impact"],
           "text": f"{label}: {value}. This {_strength(item['impact'])} {verb} the risk score."}
    if feature in SENSITIVE:
        out["note"] = ("The model learned this pattern from its training data. "
                       "It is not evidence about this person.")
    return out


def build_summary(details, claim_amount, repair_amount, assessment, doc_bill=None):
    d = details or {}
    total = _num(claim_amount) if _num(claim_amount) is not None else _num(d.get("total_claim_amount"))
    vehicle = _num(d.get("vehicle_claim"))
    injury = _num(d.get("injury_claim"))
    prop = _num(d.get("property_claim"))
    deductible = _num(d.get("policy_deductable"))
    premium = _num(d.get("policy_annual_premium"))
    _, per_accident = _parse_csl(d.get("policy_csl"))

    bill = _num(doc_bill) if _num(doc_bill) is not None else _num(repair_amount)
    bill_source = ("read from the uploaded document" if _num(doc_bill) is not None
                   else "entered by the customer")

    # ---- the money ----
    money = []
    if total is not None:
        money.append({"label": "Total amount requested", "value": _money(total)})
    for label, value in (("Vehicle damage claimed", vehicle), ("Injury claimed", injury),
                         ("Property damage claimed", prop)):
        if value is not None:
            money.append({"label": label, "value": _money(value)})
    money.append({"label": "Repair bill amount",
                  "value": f"{_money(bill)} ({bill_source})" if bill is not None else "not available"})
    if deductible is not None:
        money.append({"label": "Policy deductible", "value": _money(deductible)})
    if per_accident:
        money.append({"label": "Coverage limit per accident", "value": _money(per_accident)})
    if premium is not None:
        money.append({"label": "Annual premium", "value": _money(premium)})

    payout = None
    if total is not None and deductible is not None:
        payout = max(total - deductible, 0)
        if per_accident:
            payout = min(payout, per_accident)
        money.append({"label": "Estimated payout if the claim is genuine", "value": _money(payout)})

    # ---- fact checks ----
    checks = []
    if bill is not None and vehicle is not None and bill > 0:
        gap = vehicle - bill
        pct = gap / bill * 100
        if pct > 10:
            checks.append(("warn", f"The customer claims {_money(vehicle)} for vehicle damage, but the repair "
                                   f"bill is {_money(bill)} ({bill_source}). The claim is {_money(gap)} "
                                   f"({pct:.0f}%) higher than the bill."))
        elif pct < -10:
            checks.append(("info", f"The vehicle damage claim ({_money(vehicle)}) is lower than the repair "
                                   f"bill ({_money(bill)})."))
        else:
            checks.append(("ok", f"The vehicle damage claim ({_money(vehicle)}) matches the repair bill "
                                 f"({_money(bill)})."))
    elif bill is None:
        checks.append(("info", "No repair bill amount is available, so the vehicle damage claim "
                               "could not be compared with a bill."))

    if total is not None and payout is not None:
        text = (f"The customer is asking for {_money(total)}. After the deductible of {_money(deductible)}"
                + (f" and the coverage limit of {_money(per_accident)}" if per_accident else "")
                + f", the insurer would pay about {_money(payout)} if everything is genuine "
                  "(a simple estimate that ignores other policy terms).")
        checks.append(("info", text))
    if total is not None and per_accident:
        if total > per_accident:
            checks.append(("warn", f"The total claim ({_money(total)}) is above the policy coverage limit "
                                   f"of {_money(per_accident)} per accident."))
        else:
            checks.append(("ok", "The total claim is within the policy coverage limit."))

    bind, incident = _date(d.get("policy_bind_date")), _date(d.get("incident_date"))
    if bind and incident:
        days = (incident - bind).days
        if days < 0:
            checks.append(("warn", "The accident date is before the policy start date."))
        elif days < 90:
            checks.append(("warn", f"The accident happened only {days} days after the policy started. "
                                   "Claims soon after a new policy are checked more carefully."))
        else:
            checks.append(("ok", f"The accident happened {days:,} days after the policy started."))

    police = str(d.get("police_report_available", "")).strip().upper()
    if police == "YES":
        checks.append(("ok", "A police report is available."))
    else:
        checks.append(("warn", "No police report is recorded for this accident."))

    # ---- model reasons in plain words ----
    reasons_up = [_reason(i, True) for i in assessment.get("risk_factors", [])]
    reasons_down = [_reason(i, False) for i in assessment.get("protective_factors", [])]

    # ---- headline ----
    level = assessment["risk_level"]
    probability = assessment["fraud_probability"]
    headline = f"{level} risk. The model's fraud score for this claim is {probability * 100:.0f}%."
    if reasons_up:
        top = ", ".join(f"{r['label'].lower()} ({r['value']})" for r in reasons_up[:2])
        headline += f" The biggest reasons: {top}."
    warnings = sum(1 for status, _ in checks if status == "warn") + len(assessment.get("review_flags", []))
    if warnings:
        headline += f" {warnings} point(s) below need a human check."

    return {
        "headline": headline,
        "advice": ADVICE.get(level, ""),
        "money": money,
        "checks": [{"status": s, "text": t} for s, t in checks],
        "reasons_up": reasons_up,
        "reasons_down": reasons_down,
        "note": "These checks use simple rules on the submitted details. They help the investigator "
                "decide where to look. They are not the insurer's policy terms and not proof of fraud.",
    }