from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints

from nkfi_attendance.access.service import Access, LockedOut, PinAlreadySet, WrongPin
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import (
    current_department,
    get_access,
    get_clock,
    get_db,
    get_token,
    own_department,
    require_central_pc,
)
from nkfi_attendance.directory import service as directory

router = APIRouter(prefix="/api", tags=["access"])

Pin = Annotated[str, StringConstraints(pattern=r"^\d{4}$")]

TOO_MANY = "Too many wrong PINs. Try again in a few minutes"


class PinRequest(BaseModel):
    pin: Pin


class LoginRequest(BaseModel):
    department: str
    pin: str


class PinChangeRequest(BaseModel):
    current_pin: str
    new_pin: Pin


@router.put("/departments/{code}/pin", status_code=204, dependencies=[Depends(require_central_pc)])
def set_initial_pin(
    code: str,
    body: PinRequest,
    db: Database = Depends(get_db),
    access: Access = Depends(get_access),
):
    try:
        directory.get_department(db, code)
        access.set_initial_pin(code, body.pin)
    except directory.UnknownDepartment:
        raise HTTPException(404, "No such Department") from None
    except PinAlreadySet:
        raise HTTPException(
            409, "This Department already has an HOD PIN. Log in to change it"
        ) from None
    return Response(status_code=204)


@router.post("/departments/{code}/pin/change", status_code=204)
def change_pin(
    body: PinChangeRequest,
    code: str = Depends(own_department),
    token: str = Depends(get_token),
    access: Access = Depends(get_access),
    clock: Clock = Depends(get_clock),
):
    try:
        access.change_pin(code, body.current_pin, body.new_pin, keep_token=token, now=clock.now())
    except LockedOut:
        raise HTTPException(429, TOO_MANY) from None
    except WrongPin:
        raise HTTPException(401, "Current PIN is wrong") from None
    return Response(status_code=204)


@router.post("/logins", dependencies=[Depends(require_central_pc)])
def log_in(
    body: LoginRequest,
    db: Database = Depends(get_db),
    access: Access = Depends(get_access),
    clock: Clock = Depends(get_clock),
):
    try:
        directory.get_department(db, body.department)
        token = access.log_in(body.department, body.pin, clock.now())
    except (directory.UnknownDepartment, WrongPin):
        raise HTTPException(401, "Wrong Department or PIN") from None
    except LockedOut:
        raise HTTPException(429, TOO_MANY) from None
    return {"token": token, "department": body.department}


@router.delete("/logins", status_code=204)
def log_out(
    _: str = Depends(current_department),
    token: str = Depends(get_token),
    access: Access = Depends(get_access),
):
    access.log_out(token)
    return Response(status_code=204)


@router.get("/me")
def me(code: str = Depends(current_department), db: Database = Depends(get_db)):
    d = directory.get_department(db, code)
    return {"department": {"code": d.code, "name": d.name}}


class LecturerPinChangeRequest(BaseModel):
    current_pin: str
    new_pin: Pin


@router.post(
    "/lecturers/{lecturer_id}/pin/change",
    status_code=204,
    dependencies=[Depends(require_central_pc)],
)
def change_lecturer_pin(
    lecturer_id: int,
    body: LecturerPinChangeRequest,
    access: Access = Depends(get_access),
    clock: Clock = Depends(get_clock),
):
    try:
        access.change_lecturer_pin(lecturer_id, body.current_pin, body.new_pin, clock.now())
    except LockedOut:
        raise HTTPException(429, TOO_MANY) from None
    except WrongPin:
        raise HTTPException(401, "That Lecturer PIN is wrong") from None
    return Response(status_code=204)
