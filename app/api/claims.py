from collections import Counter
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.schemas import ClaimCreate, ClaimUpdate, check_details
from app.config import MAX_UPLOAD_MB, MAX_IMAGE_MB
from app.db import crud
from app.db.crud import DatabaseError
from app.db.database import get_db
from app.db.models import Claim
from app.ml.assess import assess_claim, DISCLAIMER
from app.ocr.analyze import analyze_document
from app.ocr.ocr_engine import save_upload, DocumentError
from app.vision.analyze import analyze_image
from app.vision.image_utils import save_image, ImageError
from app.ml.narrative import build_summary

router = APIRouter(tags=["Claims"])
MAX_FILES_PER_CLAIM = 10


def _get_claim_or_404(db, claim_id):
    claim = crud.get_claim(db, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found.")
    return claim


def _bill_from_documents(documents):
    """Repair amount that OCR read from any uploaded document."""
    for d in documents:
        value = (d.extracted_fields or {}).get("repair_amount")
        if value is not None:
            return value
    return None


# ---------- Combine many documents / images into one result for assessment ----------
_RANK = {"mismatch": 3, "match": 2, "missing": 1}


def _combine_documents(documents):
    if not documents:
        return None
    readable = [d for d in documents if d.verification]
    if not readable:
        return {"success": False,
                "error": "; ".join(d.error or "unreadable document" for d in documents)}
    merged = {}
    for d in readable:
        for field, detail in d.verification.get("details", {}).items():
            current = merged.get(field)
            if current is None or _RANK[detail["status"]] > _RANK[current["status"]]:
                merged[field] = detail          # a mismatch in any document wins
    statuses = [m["status"] for m in merged.values()]
    if not statuses or all(s == "missing" for s in statuses):
        overall = "Insufficient information"
    elif "mismatch" in statuses:
        overall = "Needs review"
    elif "missing" in statuses:
        overall = "Partially verified"
    else:
        overall = "Verified"
    return {"success": True, "verification": {"overall": overall, "details": merged}}


def _combine_images(images):
    if not images:
        return None
    readable = [i for i in images if not i.error]
    if not readable:
        return {"success": False, "error": "; ".join(i.error or "unreadable image" for i in images)}
    damages, summary = [], Counter()
    for i in readable:
        damages += (i.detections or {}).get("damages") or []
        for name, count in (i.damage_summary or {}).items():
            summary[name] += count
    available = any(not (i.damage_status or "").startswith("Damage model not installed")
                    for i in readable)
    return {"success": True,
            "vehicle_detected": any(i.vehicle_detected for i in readable),
            "damage_model_available": available,
            "damages": damages, "damage_summary": dict(summary)}


# ---------- Submit ----------
@router.post("/claims", status_code=201)
def submit_claim(payload: ClaimCreate, db: Session = Depends(get_db)):
    details, warnings = check_details(payload.claim_details)

    total = details.get("total_claim_amount")
    claim_amount = payload.claim_amount if payload.claim_amount is not None else total
    if (payload.claim_amount is not None and total is not None
            and abs(payload.claim_amount - float(total)) > 0.05 * max(float(total), 1)):
        warnings.append("claim_amount differs from total_claim_amount in claim_details.")

    claim = crud.create_claim(db, {
        "customer_name": payload.customer_name,
        "policy_number": payload.policy_number,
        "claim_amount": claim_amount,
        "repair_amount": payload.repair_amount,
        "incident_date": (payload.incident_date.isoformat() if payload.incident_date
                          else details.get("incident_date")),
        "incident_type": payload.incident_type or details.get("incident_type"),
        "incident_description": payload.incident_description,
        "claim_details": details,
    })
    return {
        "message": "Claim submitted.",
        "claim": crud.claim_to_dict(claim),
        "input_warnings": warnings,
        "next_steps": [f"POST /claims/{claim.id}/documents", f"POST /claims/{claim.id}/images",
                       f"POST /claims/{claim.id}/assess"],
    }


# ---------- Upload documents (OCR) ----------
@router.post("/claims/{claim_id}/documents", status_code=201)
def upload_document(claim_id: int, file: UploadFile = File(...),
                    db: Session = Depends(get_db)):
    claim = _get_claim_or_404(db, claim_id)
    if len(claim.documents) >= MAX_FILES_PER_CLAIM:
        raise HTTPException(400, f"Maximum {MAX_FILES_PER_CLAIM} documents per claim.")

    content = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    try:
        path = save_upload(content, file.filename or "")
    except DocumentError as e:
        raise HTTPException(status_code=400, detail=str(e))

    submitted = {"policy_number": claim.policy_number, "customer_name": claim.customer_name,
                 "claim_amount": claim.claim_amount, "repair_amount": claim.repair_amount}
    submitted = {k: v for k, v in submitted.items() if v is not None}

    result = analyze_document(path, submitted)
    doc = crud.add_document_result(db, claim.id, result, file_path=str(path))
    if not result["success"]:
        raise HTTPException(status_code=422, detail={
            "message": result["error"], "document_id": doc.id,
            "note": "The failed attempt was recorded for this claim."})

    return {"document_id": doc.id, "claim_id": claim.id,
            "extraction_method": result["extraction_method"],
            "extracted_fields": result["extracted_fields"],
            "overall_status": doc.overall_status,
            "verification": result["verification"]}


# ---------- Upload accident images (YOLO) ----------
@router.post("/claims/{claim_id}/images", status_code=201)
def upload_image(claim_id: int, file: UploadFile = File(...),
                 db: Session = Depends(get_db)):
    claim = _get_claim_or_404(db, claim_id)
    if len(claim.images) >= MAX_FILES_PER_CLAIM:
        raise HTTPException(400, f"Maximum {MAX_FILES_PER_CLAIM} images per claim.")

    content = file.file.read(MAX_IMAGE_MB * 1024 * 1024 + 1)
    try:
        path = save_image(content, file.filename or "")
    except ImageError as e:
        raise HTTPException(status_code=400, detail=str(e))

    result = analyze_image(path)
    img = crud.add_image_result(db, claim.id, result, image_path=str(path))
    if not result["success"]:
        raise HTTPException(status_code=422, detail={
            "message": result["error"], "image_id": img.id,
            "note": "The failed attempt was recorded for this claim."})

    return {"image_id": img.id, "claim_id": claim.id,
            "vehicle_detected": result["vehicle_detected"],
            "vehicle_note": result["vehicle_note"],
            "damage_status": result["damage_status"],
            "damages": result["damages"], "damage_summary": result["damage_summary"],
            "annotated_image_url": f"/claims/{claim.id}/images/{img.id}/annotated"}


# ---------- Assess (XGBoost + SHAP + risk + flags) ----------
@router.post("/claims/{claim_id}/assess")
def assess(claim_id: int, db: Session = Depends(get_db)):
    claim = _get_claim_or_404(db, claim_id)
    details, warnings = check_details(claim.claim_details or {})

    doc_result = _combine_documents(claim.documents)
    img_result = _combine_images(claim.images)
    assessment = assess_claim(details, doc_result, img_result)

    extra = []
    if not claim.documents:
        extra.append("No supporting documents were provided, so the claim details "
                     "could not be checked against a document.")
    bad_docs = sum(1 for d in claim.documents if not d.verification)
    if doc_result and doc_result["success"] and bad_docs:
        extra.append(f"{bad_docs} uploaded document(s) could not be read.")
    bad_imgs = sum(1 for i in claim.images if i.error)
    if img_result and img_result["success"] and bad_imgs:
        extra.append(f"{bad_imgs} uploaded image(s) could not be analysed.")
    if extra:
        assessment["review_flags"].extend(extra)
        assessment["human_review_recommended"] = True

    assessment["plain_summary"] = build_summary(
        details, claim.claim_amount, claim.repair_amount, assessment,
        _bill_from_documents(claim.documents))

    crud.save_assessment(db, claim.id, assessment)
    return {"claim_id": claim.id, "claim_number": claim.claim_number,
            "documents_used": sum(1 for d in claim.documents if d.verification),
            "images_used": sum(1 for i in claim.images if not i.error),
            "input_warnings": warnings, **assessment}

# ---------- Read ----------
@router.get("/claims")
def list_all_claims(risk_level: Optional[Literal["Low", "Medium", "High"]] = None,
                    sort_by_risk: bool = False,
                    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
                    db: Session = Depends(get_db)):
    claims = crud.list_claims(db, risk_level=risk_level, sort_by_risk=sort_by_risk,
                              skip=skip, limit=limit)
    return {"count": len(claims),
            "claims": [crud.claim_to_dict(c, include_children=False) for c in claims]}


@router.get("/claims/by-risk")
def claims_by_risk(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
                   db: Session = Depends(get_db)):
    """High first, then Medium, then Low, then not-yet-assessed."""
    claims = crud.list_claims(db, sort_by_risk=True, skip=skip, limit=limit)
    return {"count": len(claims),
            "claims": [crud.claim_to_dict(c, include_children=False) for c in claims]}


@router.get("/stats")
def statistics(db: Session = Depends(get_db)):
    try:
        total = db.execute(select(func.count(Claim.id))).scalar_one()
        risk_rows = db.execute(select(Claim.risk_level, func.count(Claim.id))
                               .group_by(Claim.risk_level)).all()
        status_rows = db.execute(select(Claim.status, func.count(Claim.id))
                                 .group_by(Claim.status)).all()
        avg = db.execute(select(func.avg(Claim.fraud_probability))).scalar()
    except SQLAlchemyError as e:
        db.rollback()
        raise DatabaseError("Could not read statistics.") from e
    return {"total_claims": total,
            "by_risk_level": {(k or "Not assessed"): v for k, v in risk_rows},
            "by_status": {k: v for k, v in status_rows},
            "average_fraud_probability": round(avg, 4) if avg is not None else None}


@router.get("/claims/{claim_id}")
def get_claim_details(claim_id: int, db: Session = Depends(get_db)):
    return crud.claim_to_dict(_get_claim_or_404(db, claim_id))


@router.get("/claims/{claim_id}/explanation")
def get_explanation(claim_id: int, db: Session = Depends(get_db)):
    claim = _get_claim_or_404(db, claim_id)
    if claim.risk_level is None:
        raise HTTPException(409, f"Claim {claim_id} is not assessed yet. "
                                 f"Call POST /claims/{claim_id}/assess first.")
    return {"claim_number": claim.claim_number,
            "fraud_probability": claim.fraud_probability,
            "risk_level": claim.risk_level,
            "explanation": claim.explanation,
            "review_flags": claim.review_flags,
            "human_review_recommended": claim.human_review_recommended,
            "disclaimer": DISCLAIMER}


@router.get("/claims/{claim_id}/images/{image_id}/annotated")
def get_annotated_image(claim_id: int, image_id: int, db: Session = Depends(get_db)):
    claim = _get_claim_or_404(db, claim_id)
    image = next((i for i in claim.images if i.id == image_id), None)
    if image is None or not image.annotated_image_path:
        raise HTTPException(404, "Annotated image not found for this claim.")
    path = Path(image.annotated_image_path)
    if not path.exists():
        raise HTTPException(404, "The image file is missing on the server.")
    return FileResponse(path, media_type="image/jpeg")


# ---------- Update ----------
@router.patch("/claims/{claim_id}")
def update_claim(claim_id: int, payload: ClaimUpdate, db: Session = Depends(get_db)):
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(400, "No fields to update.")
    claim = crud.update_claim(db, claim_id, **changes)
    if claim is None:
        raise HTTPException(404, f"Claim {claim_id} not found.")
    return {"message": "Claim updated. If you changed amounts or names, "
                       "upload the documents again and re-run /assess.",
            "claim": crud.claim_to_dict(claim)}