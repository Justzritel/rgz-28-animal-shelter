from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from .models import Status

PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
AnimalName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Age = Annotated[int, Field(strict=True, ge=0, le=130)]

class AdoptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_name: PersonName
    candidate_age: Age
    phone: Phone
    animal_name: AnimalName
    housing_confirmed: StrictBool


class AdoptionRead(AdoptionCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    status: Status
    created_at: datetime
    updated_at: datetime
    volunteer_result: bool | None
    vet_result: bool | None


class AdoptionList(BaseModel):
    items: list[AdoptionRead]
    total: int


class ActionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: Annotated[str, Field(max_length=500)] | None = None
    candidate_name: PersonName | None = None
    candidate_age: Age | None = None
    phone: Phone | None = None
    animal_name: AnimalName | None = None
    housing_confirmed: StrictBool | None = None
    result: StrictBool | None = None


class HistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    adoption_id: UUID
    action: str
    from_status: Status | None
    to_status: Status
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime


class Health(BaseModel):
    status: str
    db: str


class ErrorResponse(BaseModel):
    error: str
    detail: str
