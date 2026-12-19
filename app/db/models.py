from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (String, Float, Integer, Boolean, Text, JSON,
                        DateTime, ForeignKey)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def _now():
    return datetime.now(timezone.utc)


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)

    # Customer and policy
    customer_name: Mapped[str] = mapped_column(String(120))
    policy_number: Mapped[str] = mapped_column(String(50), index=True)

    # Claim and accident
    claim_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    repair_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    incident_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    incident_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    incident_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    claim_details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # all model inputs

    # Workflow and results
    status: Mapped[str] = mapped_column(String(30), default="Submitted")
    fraud_probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    risk_level: Mapped[Optional[str]] = mapped_column(String(10), index=True, nullable=True)
    explanation: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)    # SHAP factors
    review_flags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    human_review_recommended: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=_now, onupdate=_now)

    documents: Mapped[list["Document"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan")
    images: Mapped[list["ImageAnalysis"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    extraction_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    extracted_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extracted_fields: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    verification: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    overall_status: Mapped[str] = mapped_column(String(50), default="Unknown")
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    claim: Mapped["Claim"] = relationship(back_populates="documents")


class ImageAnalysis(Base):
    __tablename__ = "image_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    annotated_image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    vehicle_detected: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    detections: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)  # vehicles + damages
    damage_summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    damage_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    claim: Mapped["Claim"] = relationship(back_populates="images")