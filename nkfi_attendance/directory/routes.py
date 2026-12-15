from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import get_db, own_department, require_central_pc
from nkfi_attendance.directory import service

router = APIRouter(prefix="/api/departments", tags=["directory"])


@router.get("", dependencies=[Depends(require_central_pc)])
def list_departments(db: Database = Depends(get_db)):
    return [
        {"code": d.code, "name": d.name, "has_pin": d.has_pin} for d in service.list_departments(db)
    ]


@router.get("/{code}")
def get_department(code: str = Depends(own_department), db: Database = Depends(get_db)):
    try:
        d = service.get_department(db, code)
    except service.UnknownDepartment:
        raise HTTPException(404, "No such Department") from None
    return {"code": d.code, "name": d.name}
