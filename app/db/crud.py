import uuid

from sqlalchemy import select, case
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import Claim, Document, ImageAnalysis


class DatabaseError(Exception):
    """Raised when a database operation fails."""


UPDATABLE_FIELDS = {"customer_name", "policy_number", "claim_amount", "repair_amount",
                    "incident_date", "incident_type", "incident_description",
                    "claim_details", "status"}


def _jsonable(obj):
    """Make any value safe to store as JSON (numpy values, NaN, dates)."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "item"):
        obj = obj.item()
    if isinstance(obj, float) and obj != obj:      # NaN
        return None
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


def _save(db, obj=None):
    try:
        if obj is not None:
            db.add(obj)
        db.commit()
        if obj is not None:
            db.refresh(obj)
        return obj
    except SQLAlchemyError as e:
        db.rollback()
        raise DatabaseError(f"Database error ({e.__class__.__name__}). "
                            "The change was not saved.") from e


def _read(db, query):
    try:
        return db.execute(query)
    except SQLAlchemyError as e:
        db.rollback()
        raise DatabaseError(f"Database read error ({e.__class__.__name__}).") from e


# ---------------- Claims ----------------

def create_claim(db, data: dict) -> Claim:
    name = str(data.get("customer_name") or "").strip()
    policy = str(data.get("policy_number") or "").strip()
    if not name or not policy:
        raise ValueError("customer_name and policy_number are required.")

    claim = Claim(
        claim_number="CLM-" + uuid.uuid4().hex[:10].upper(),
        customer_name=name,
        policy_number=policy,
        claim_amount=data.get("claim_amount"),
        repair_amount=data.get("repair_amount"),
        incident_date=data.get("incident_date"),
        incident_type=data.get("incident_type"),
        incident_description=data.get("incident_description"),
        claim_details=_jsonable(data.get("claim_details") or {}),
        status="Submitted",
    )
    return _save(db, claim)


def get_claim(db, claim_id: int):
    return _read(db, select(Claim).where(Claim.id == claim_id)).scalar_one_or_none()


def get_claim_by_number(db, claim_number: str):
    return _read(db, select(Claim).where(
        Claim.claim_number == claim_number)).scalar_one_or_none()


def list_claims(db, risk_level=None, sort_by_risk=False, skip=0, limit=100):
    query = select(Claim)
    if risk_level:
        query = query.where(Claim.risk_level == risk_level)
    if sort_by_risk:
        order = case((Claim.risk_level == "High", 3),
                     (Claim.risk_level == "Medium", 2),
                     (Claim.risk_level == "Low", 1), else_=0)
        query = query.order_by(order.desc(), Claim.fraud_probability.desc())
    else:
        query = query.order_by(Claim.created_at.desc())
    return list(_read(db, query.offset(skip).limit(limit)).scalars().all())


def update_claim(db, claim_id: int, **fields):
    unknown = set(fields) - UPDATABLE_FIELDS
    if unknown:
        raise ValueError(f"Cannot update: {sorted(unknown)}")
    claim = get_claim(db, claim_id)
    if claim is None:
        return None
    for key, value in fields.items():
        setattr(claim, key, _jsonable(value) if key == "claim_details" else value)
    return _save(db, claim)


def save_assessment(db, claim_id: int, assessment: dict):
    """Store the fraud probability, risk level and SHAP explanation."""
    claim = get_claim(db, claim_id)
    if claim is None:
        return None
    claim.fraud_probability = assessment["fraud_probability"]
    claim.risk_level = assessment["risk_level"]
    claim.explanation = _jsonable({
        "risk_factors": assessment["risk_factors"],
        "protective_factors": assessment["protective_factors"],
        "thresholds": assessment.get("thresholds"),
        "plain_summary": assessment.get("plain_summary"),
    })
    claim.review_flags = _jsonable(assessment["review_flags"])
    claim.human_review_recommended = assessment["human_review_recommended"]
    claim.status = "Assessed"
    return _save(db, claim)


# ---------------- Documents and images ----------------

def add_document_result(db, claim_id: int, result: dict, file_path=None):
    if get_claim(db, claim_id) is None:
        raise ValueError(f"Claim {claim_id} not found.")
    if result.get("success"):
        doc = Document(
            claim_id=claim_id,
            file_path=result.get("file_path") or file_path,
            extraction_method=result.get("extraction_method"),
            extracted_text=result.get("extracted_text"),
            extracted_fields=_jsonable(result.get("extracted_fields")),
            verification=_jsonable(result.get("verification")),
            overall_status=result["verification"]["overall"],
        )
    else:
        doc = Document(claim_id=claim_id, file_path=file_path,
                       overall_status="Failed", error=result.get("error"))
    return _save(db, doc)


def add_image_result(db, claim_id: int, result: dict, image_path=None):
    if get_claim(db, claim_id) is None:
        raise ValueError(f"Claim {claim_id} not found.")
    if result.get("success"):
        img = ImageAnalysis(
            claim_id=claim_id,
            image_path=result.get("image_path") or image_path,
            annotated_image_path=result.get("annotated_image_path"),
            vehicle_detected=result.get("vehicle_detected"),
            detections=_jsonable({"vehicles": result.get("vehicles"),
                                  "damages": result.get("damages")}),
            damage_summary=_jsonable(result.get("damage_summary")),
            damage_status=result.get("damage_status"),
        )
    else:
        img = ImageAnalysis(claim_id=claim_id, image_path=image_path,
                            error=result.get("error"))
    return _save(db, img)


# ---------------- Convert to plain dictionaries (for the API) ----------------

def claim_to_dict(claim: Claim, include_children=True) -> dict:
    data = {
        "id": claim.id,
        "claim_number": claim.claim_number,
        "customer_name": claim.customer_name,
        "policy_number": claim.policy_number,
        "claim_amount": claim.claim_amount,
        "repair_amount": claim.repair_amount,
        "incident_date": claim.incident_date,
        "incident_type": claim.incident_type,
        "incident_description": claim.incident_description,
        "status": claim.status,
        "fraud_probability": claim.fraud_probability,
        "risk_level": claim.risk_level,
        "explanation": claim.explanation,
        "review_flags": claim.review_flags,
        "human_review_recommended": claim.human_review_recommended,
        "created_at": claim.created_at.isoformat() if claim.created_at else None,
        "updated_at": claim.updated_at.isoformat() if claim.updated_at else None,
    }
    if include_children:
        data["documents"] = [{
            "id": d.id, "file_path": d.file_path,
            "overall_status": d.overall_status,
            "extracted_fields": d.extracted_fields,
            "verification": d.verification, "error": d.error,
        } for d in claim.documents]
        data["images"] = [{
            "id": i.id, "image_path": i.image_path,
            "annotated_image_path": i.annotated_image_path,
            "vehicle_detected": i.vehicle_detected,
            "damage_summary": i.damage_summary,
            "damage_status": i.damage_status, "error": i.error,
        } for i in claim.images]
    return data