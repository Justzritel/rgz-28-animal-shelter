from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from .db import get_db
from .models import AdoptionRequest, History, Status, adoption_numbers
from .schemas import (
    ActionBody, AdoptionCreate, AdoptionList, AdoptionRead, ErrorResponse, Health, HistoryRead,
)
from .states import states

app = FastAPI(title="Приют для животных")
router = APIRouter(
    prefix="/api/v1/adoption-requests",
    responses={code: {"model": ErrorResponse} for code in (403, 404, 409, 422, 500)},
)
DB = Annotated[Session, Depends(get_db)]
Role = Annotated[str, Header(alias="X-Role", min_length=1, max_length=24)]
Actor = Annotated[str, Header(alias="X-Actor", min_length=1, max_length=120)]

error_codes = {
    403: "forbidden",
    404: "not_found",
    409: "invalid_action",
    422: "invalid_data",
    500: "internal_error",
    503: "database_unavailable",
}


@app.exception_handler(StarletteHTTPException)
async def http_error(_, error):
    return JSONResponse(
        status_code=error.status_code,
        content={
            "error": error_codes.get(error.status_code, f"http_{error.status_code}"),
            "detail": str(error.detail),
        },
        headers=error.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(_, error):
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    return JSONResponse(
        status_code=422,
        content={"error": "invalid_data", "detail": f"{field}: {first['msg']}"},
    )


@app.exception_handler(Exception)
async def server_error(_, error):
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "detail": "Внутренняя ошибка сервера"},
    )


def find_request(db, request_id, lock=False):
    query = select(AdoptionRequest).where(AdoptionRequest.id == request_id)
    if lock:
        query = query.with_for_update()
    request = db.scalar(query)
    if request is None:
        raise HTTPException(404, "Заявка не найдена")
    return request


@router.post("", response_model=AdoptionRead, status_code=201)
def create_request(body: AdoptionCreate, role: Role, actor: Actor, db: DB):
    if role != "candidate":
        raise HTTPException(403, "Заявку может создать кандидат")
    with db.begin():
        number = db.scalar(select(adoption_numbers.next_value()))
        request = AdoptionRequest(number=f"AD-{number:06d}", **body.model_dump())
        db.add(request)
        db.flush()
        db.add(History(
            adoption_id=request.id,
            action="create",
            to_status=request.status,
            actor_role=role,
            actor=actor,
        ))
    return request


@router.get("", response_model=AdoptionList)
def list_requests(
    db: DB,
    status: Annotated[list[Status] | None, Query()] = None,
    created_from: AwareDatetime | None = None,
    created_to: AwareDatetime | None = None,
    animal_name: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if created_from is not None and created_to is not None and created_from > created_to:
        raise HTTPException(422, "Начало периода позже окончания")
    conditions = []
    if status:
        conditions.append(AdoptionRequest.status.in_(status))
    if created_from is not None:
        conditions.append(AdoptionRequest.created_at >= created_from)
    if created_to is not None:
        conditions.append(AdoptionRequest.created_at <= created_to)
    if animal_name is not None:
        conditions.append(AdoptionRequest.animal_name == animal_name)
    total = db.scalar(select(func.count()).select_from(AdoptionRequest).where(*conditions))
    items = db.scalars(
        select(AdoptionRequest).where(*conditions)
        .order_by(AdoptionRequest.created_at.desc(), AdoptionRequest.id.desc())
        .limit(limit).offset(offset)
    ).all()
    return {"items": items, "total": total}


@router.get("/{id}", response_model=AdoptionRead)
def get_request(id: UUID, db: DB):
    return find_request(db, id)


@router.get("/{id}/actions", response_model=list[str])
def available_actions(id: UUID, role: Role, db: DB):
    request = find_request(db, id)
    state = states[request.status]()
    return [action for action, (allowed_role, _) in state.actions.items() if role == allowed_role]


@router.post("/{id}/actions/{action}", response_model=AdoptionRead)
def perform_action(id: UUID, action: str, role: Role, actor: Actor, db: DB, body: ActionBody | None = None):
    body = body or ActionBody()
    with db.begin():
        request = find_request(db, id, lock=True)
        previous = request.status
        state = states[previous]()
        if action not in state.actions:
            raise HTTPException(409, "Действие недоступно в текущем состоянии")
        allowed_role, target = state.actions[action]
        if role != allowed_role:
            raise HTTPException(403, "У роли нет права на это действие")
        changes = body.model_dump(exclude={"comment"}, exclude_none=True)
        request.status = state.apply(request, action, changes, target)
        request.updated_at = datetime.now(UTC)
        db.add(History(
            adoption_id=request.id,
            action=action,
            from_status=previous,
            to_status=request.status,
            actor_role=role,
            actor=actor,
            comment=body.comment,
        ))
    return request


@router.get("/{id}/history", response_model=list[HistoryRead])
def get_history(id: UUID, db: DB):
    find_request(db, id)
    return db.scalars(select(History).where(History.adoption_id == id).order_by(History.id)).all()


@app.get("/health", response_model=Health, responses={503: {"model": ErrorResponse}})
def health(db: DB):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(503, "База данных недоступна") from error
    return {"status": "ok", "db": "ok"}


app.include_router(router)
