from datetime import date
from typing import Any, Literal, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from app.ml.input_check import validate_claim_details, ClaimValidationError

Status = Literal["Submitted", "Assessed", "Under review", "Escalated", "Closed"]


class ClaimCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    policy_number: str = Field(min_length=3, max_length=50)
    claim_amount: Optional[float] = Field(default=None, gt=0)
    repair_amount: Optional[float] = Field(default=None, ge=0)
    incident_date: Optional[date] = None
    incident_type: Optional[str] = Field(default=None, max_length=80)
    incident_description: Optional[str] = Field(default=None, max_length=2000)
    claim_details: dict[str, Any]

    @field_validator("customer_name", "policy_number")
    @classmethod
    def strip_text(cls, v):
        v = v.strip()
        if len(v) < 2:
            raise ValueError("must not be blank")
        return v

    @field_validator("incident_date")
    @classmethod
    def not_in_future(cls, v):
        if v and v > date.today():
            raise ValueError("incident_date cannot be in the future")
        return v


class ClaimUpdate(BaseModel):
    model_config = {"extra": "forbid"}     # unknown fields are rejected

    customer_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    policy_number: Optional[str] = Field(default=None, min_length=3, max_length=50)
    claim_amount: Optional[float] = Field(default=None, gt=0)
    repair_amount: Optional[float] = Field(default=None, ge=0)
    incident_type: Optional[str] = Field(default=None, max_length=80)
    incident_description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[Status] = None


class PredictRequest(BaseModel):
    claim_details: dict[str, Any]


def check_details(details):
    """Validate model inputs. Turns problems into a clear HTTP 422 error."""
    try:
        return validate_claim_details(details)
    except ClaimValidationError as e:
        raise HTTPException(status_code=422, detail={
            "message": "claim_details is invalid", "errors": e.errors})