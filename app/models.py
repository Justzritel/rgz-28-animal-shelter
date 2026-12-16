from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Sequence, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Status(StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    CHECKS = "checks"
    DECISION = "decision"
    APPROVED = "approved"
    ADOPTED = "adopted"
    REJECTED = "rejected"
    EXPIRED = "expired"


status_values = ", ".join(f"'{status}'" for status in Status)
adoption_numbers = Sequence("adoption_numbers", metadata=Base.metadata)


class AdoptionRequest(Base):
    __tablename__ = "adoption_requests"
    __table_args__ = (
        CheckConstraint(f"status IN ({status_values})", name="valid_adoption_status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    number: Mapped[str] = mapped_column(String(24), unique=True)
    status: Mapped[str] = mapped_column(String(16), default=Status.DRAFT, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    candidate_name: Mapped[str] = mapped_column(String(120))
    candidate_age: Mapped[int]
    phone: Mapped[str] = mapped_column(String(32))
    animal_name: Mapped[str] = mapped_column(String(100))
    housing_confirmed: Mapped[bool]
    volunteer_result: Mapped[bool | None]
    vet_result: Mapped[bool | None]


class History(Base):
    __tablename__ = "adoption_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    adoption_id: Mapped[UUID] = mapped_column(ForeignKey("adoption_requests.id"), index=True)
    action: Mapped[str] = mapped_column(String(24))
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    actor_role: Mapped[str] = mapped_column(String(24))
    actor: Mapped[str] = mapped_column(String(120))
    comment: Mapped[str | None] = mapped_column(String(500))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
