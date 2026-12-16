from fastapi import HTTPException

from .models import Status


class State:
    actions = {}

    def apply(self, request, action, changes, target):
        if changes:
            raise HTTPException(422, "Для этого действия изменяемые поля не предусмотрены")
        return target


class Draft(State):
    actions = {"submit": ("candidate", Status.REVIEW)}

    def apply(self, request, action, changes, target):
        if "result" in changes:
            raise HTTPException(422, "При отправке нельзя записывать результат проверки")
        for field, value in changes.items():
            setattr(request, field, value)
        return target


class Review(State):
    actions = {
        "reject": ("curator", Status.REJECTED),
        "return_for_revision": ("curator", Status.DRAFT),
        "start_checks": ("curator", Status.CHECKS),
    }

    def apply(self, request, action, changes, target):
        super().apply(request, action, changes, target)
        if request.candidate_age < 18:
            expected = "reject"
        elif not request.housing_confirmed:
            expected = "return_for_revision"
        else:
            expected = "start_checks"
        if action != expected:
            raise HTTPException(422, "Действие не соответствует возрасту и сведениям об условиях")
        return target


class Checks(State):
    actions = {
        "record_volunteer": ("volunteer", Status.CHECKS),
        "record_vet": ("vet", Status.CHECKS),
    }

    def apply(self, request, action, changes, target):
        if changes.keys() != {"result"}:
            raise HTTPException(422, "Укажите только результат проверки")
        field = "volunteer_result" if action == "record_volunteer" else "vet_result"
        if getattr(request, field) is not None:
            raise HTTPException(422, "Результат этой проверки уже записан")
        setattr(request, field, changes["result"])
        if request.volunteer_result is not None and request.vet_result is not None:
            return Status.DECISION
        return target


class Decision(State):
    actions = {"approve": ("curator", Status.APPROVED), "reject": ("curator", Status.REJECTED)}

    def apply(self, request, action, changes, target):
        super().apply(request, action, changes, target)
        both_passed = request.volunteer_result is True and request.vet_result is True
        if (action == "approve") != both_passed:
            raise HTTPException(422, "Действие не соответствует результатам двух проверок")
        return target


class Approved(State):
    actions = {"handover": ("curator", Status.ADOPTED), "expire": ("system", Status.EXPIRED)}


class Adopted(State):
    pass


class Rejected(State):
    pass


class Expired(State):
    pass


states = {
    Status.DRAFT: Draft,
    Status.REVIEW: Review,
    Status.CHECKS: Checks,
    Status.DECISION: Decision,
    Status.APPROVED: Approved,
    Status.ADOPTED: Adopted,
    Status.REJECTED: Rejected,
    Status.EXPIRED: Expired,
}
