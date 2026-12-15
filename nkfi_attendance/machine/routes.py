from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import get_db, get_role
from nkfi_attendance.machine import service
from nkfi_attendance.machine.service import Role

router = APIRouter(prefix="/api/setup", tags=["machine"])


class SetupRequest(BaseModel):
    role: Role


@router.get("")
def setup_status(role: str | None = Depends(get_role)):
    return {"configured": role is not None, "role": role}


@router.post("", status_code=201)
def set_up(body: SetupRequest, db: Database = Depends(get_db)):
    try:
        service.set_up(db, body.role)
    except service.AlreadySetUp:
        raise HTTPException(409, "This machine is already set up") from None
    return {"role": body.role}
