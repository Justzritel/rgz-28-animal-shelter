from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db import get_db
from app.main import app

client = TestClient(app)
path = "/api/v1/adoption-requests"


def headers(role):
    return {"X-Role": role, "X-Actor": "Test"}


def create(**changes):
    body = {
        "candidate_name": "Иван",
        "candidate_age": 25,
        "phone": "+7 900 000 00 00",
        "animal_name": "Марта",
        "housing_confirmed": True,
    }
    return client.post(path, headers=headers("candidate"), json=body | changes)


def act(id, action, role, **body):
    return client.post(f"{path}/{id}/actions/{action}", headers=headers(role), json=body)


def history(id):
    return client.get(f"{path}/{id}/history").json()


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_database_unavailable():
    class BrokenSession:
        def execute(self, _):
            raise SQLAlchemyError("down")

    def override_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = override_db
    try:
        response = client.get("/health")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json() == {"error": "database_unavailable", "detail": "База данных недоступна"}


def test_create_and_get():
    response = create()
    assert response.status_code == 201
    request = response.json()
    assert request["number"].startswith("AD-")
    assert request["status"] == "draft"
    id = request["id"]
    assert client.get(f"{path}/{id}").json() == request
    record, = history(id)
    assert (record["action"], record["from_status"], record["to_status"]) == ("create", None, "draft")


def test_return_for_revision_and_resubmit():
    id = create(housing_confirmed=False).json()["id"]
    assert act(id, "submit", "candidate").json()["status"] == "review"
    role_actions = client.get(f"{path}/{id}/actions", headers=headers("curator")).json()
    assert set(role_actions) == {"reject", "return_for_revision", "start_checks"}
    assert act(id, "start_checks", "curator").status_code == 422
    assert act(id, "return_for_revision", "curator", comment="Уточните условия").json()["status"] == "draft"
    assert act(id, "submit", "candidate", housing_confirmed=True).status_code == 200
    assert act(id, "start_checks", "curator").json()["status"] == "checks"
    assert [entry["action"] for entry in history(id)] == [
        "create", "submit", "return_for_revision", "submit", "start_checks",
    ]


def test_invalid_action_and_role():
    id = create().json()["id"]
    response = act(id, "approve", "curator")
    assert response.status_code == 409
    assert response.json()["error"] == "invalid_action"
    assert act(id, "submit", "curator").status_code == 403
    assert [entry["action"] for entry in history(id)] == ["create"]


@pytest.mark.parametrize("first,second", [
    (("record_volunteer", "volunteer"), ("record_vet", "vet")),
    (("record_vet", "vet"), ("record_volunteer", "volunteer")),
])
def test_parallel_checks_and_handover(first, second):
    id = create().json()["id"]
    assert act(id, "submit", "candidate").status_code == 200
    assert act(id, "start_checks", "curator").status_code == 200
    assert act(id, *first, result=True).json()["status"] == "checks"
    assert act(id, *first, result=True).status_code == 422
    assert act(id, *second, result=True).json()["status"] == "decision"
    assert act(id, "approve", "curator").json()["status"] == "approved"
    assert act(id, "handover", "curator").json()["status"] == "adopted"
    assert act(id, "expire", "system").status_code == 409


def test_negative_review_and_negative_check():
    id = create(candidate_age=17).json()["id"]
    assert act(id, "submit", "candidate").status_code == 200
    assert act(id, "reject", "curator").json()["status"] == "rejected"

    id = create().json()["id"]
    assert act(id, "submit", "candidate").status_code == 200
    assert act(id, "start_checks", "curator").status_code == 200
    assert act(id, "record_volunteer", "volunteer", result=False).status_code == 200
    assert act(id, "record_vet", "vet", result=True).json()["status"] == "decision"
    assert act(id, "approve", "curator").status_code == 422
    assert act(id, "reject", "curator").json()["status"] == "rejected"


def test_expiry_by_system():
    id = create().json()["id"]
    assert act(id, "submit", "candidate").status_code == 200
    assert act(id, "start_checks", "curator").status_code == 200
    assert act(id, "record_vet", "vet", result=True).status_code == 200
    assert act(id, "record_volunteer", "volunteer", result=True).status_code == 200
    assert act(id, "approve", "curator").status_code == 200
    assert act(id, "expire", "curator").status_code == 403
    assert act(id, "expire", "system").json()["status"] == "expired"


def test_filters_pagination_and_validation():
    name = str(uuid4())
    first = create(animal_name=name).json()
    second = create(animal_name=name).json()
    assert act(second["id"], "submit", "candidate").status_code == 200
    response = client.get(path, params={
        "animal_name": name,
        "status": ["draft", "review"],
        "created_from": first["created_at"],
        "created_to": second["created_at"],
        "limit": 1,
        "offset": 1,
    })
    assert response.json() == {"items": [first], "total": 2}
    response = client.get(path, params={"limit": 101})
    assert response.status_code == 422
    assert set(response.json()) == {"error", "detail"}
    assert create(candidate_age=-1).status_code == 422
    assert client.get(f"{path}/{uuid4()}").status_code == 404


def test_create_forbidden_for_curator():
    body = {
        "candidate_name": "Иван",
        "candidate_age": 25,
        "phone": "+7 900 000 00 00",
        "animal_name": "Марта",
        "housing_confirmed": True,
    }
    response = client.post(path, headers=headers("curator"), json=body)
    assert response.status_code == 403
    assert response.json()["error"] == "forbidden"


def test_invalid_date_range_and_action_fields():
    response = client.get(path, params={
        "created_from": "2026-12-02T00:00:00Z",
        "created_to": "2026-12-01T00:00:00Z",
    })
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_data"
    assert set(response.json()) == {"error", "detail"}

    id = create().json()["id"]
    for payload in ({"result": True}, {"unknown_field": 1}):
        response = act(id, "submit", "candidate", **payload)
        assert response.status_code == 422
        assert response.json()["error"] == "invalid_data"
        assert set(response.json()) == {"error", "detail"}


def test_available_actions_by_role_and_state():
    id = create().json()["id"]
    assert act(id, "submit", "candidate").status_code == 200
    assert act(id, "start_checks", "curator").status_code == 200
    assert client.get(f"{path}/{id}/actions", headers=headers("volunteer")).json() == ["record_volunteer"]
    assert client.get(f"{path}/{id}/actions", headers=headers("vet")).json() == ["record_vet"]
    assert act(id, "record_volunteer", "volunteer", result=True).status_code == 200
    assert act(id, "record_vet", "vet", result=True).status_code == 200
    assert act(id, "approve", "curator").status_code == 200
    assert client.get(f"{path}/{id}/actions", headers=headers("curator")).json() == ["handover"]
    assert client.get(f"{path}/{id}/actions", headers=headers("system")).json() == ["expire"]
    assert act(id, "handover", "curator").status_code == 200
    assert client.get(f"{path}/{id}/actions", headers=headers("curator")).json() == []
    assert client.get(f"{path}/{id}/actions", headers=headers("system")).json() == []
