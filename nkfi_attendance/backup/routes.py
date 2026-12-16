from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from nkfi_attendance.backup import service
from nkfi_attendance.backup.offsite import OffsiteSettings
from nkfi_attendance.backup.service import BackupTimer, Interval
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import current_department, get_clock, get_db
from nkfi_attendance.machine import service as machine

router = APIRouter(prefix="/api", tags=["backup"])

Db = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]
HodDepartment = Annotated[str, Depends(current_department)]

MAX_BACKUP = 2 * 1024**3  # far above a Central PC's database; refuses a wrong, huge file

DRIVE_MISSING = (
    "The Backup Drive isn't plugged in, or its folder has moved. Plug in the USB drive and"
    " try again, or choose its folder again under Backups"
)


def get_backup_timer(request: Request) -> BackupTimer:
    return request.app.state.backup_timer


class SettingsRequest(BaseModel):
    folder: str = Field(min_length=1)
    interval: Interval


class OffsiteRequest(BaseModel):
    url: str
    bucket: str = Field(min_length=1)
    key: str = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def https_only(cls, url: str) -> str:
        url = url.strip()
        if not url.startswith("https://"):
            raise ValueError("The Supabase address starts with https://. Copy it again")
        return url


def _backup_json(backup: service.Backup | None):
    if backup is None:
        return None
    return {"made_at": backup.made_at.isoformat(), "file_name": backup.file_name}


@router.get("/backup")
def backup_status(_: HodDepartment, db: Db, clock: ClockDep):
    s = service.status(db, clock.now())
    attempt = s.last_attempt
    return {
        "settings": s.settings
        and {"folder": str(s.settings.folder), "interval": s.settings.interval},
        # The key stays on the Central PC: only where the copy goes is shown.
        "offsite": s.offsite and {"url": s.offsite.url, "bucket": s.offsite.bucket},
        "drive_present": s.drive_present,
        "last_backup": _backup_json(s.last_backup),
        "last_attempt": attempt
        and {
            "attempted_at": attempt.attempted_at.isoformat(),
            "problem": attempt.problem,
            "offsite": attempt.offsite,
        },
        "next_due_on": s.next_due_on and s.next_due_on.isoformat(),
        "warnings": list(s.warnings),
    }


@router.put("/backup/settings", status_code=204)
def set_backup_settings(
    body: SettingsRequest,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
    timer: Annotated[BackupTimer, Depends(get_backup_timer)],
):
    """Save where backups go and how often, then make one straight away if it is due."""
    folder = Path(body.folder.strip())
    try:
        service.set_settings(db, folder, body.interval, department, clock.now())
    except service.FolderMissing:
        raise HTTPException(
            422,
            "There's no folder at that path. Plug in the USB drive, make a folder on it for"
            " backups, and copy the folder's full path, such as E:\\NKFI backups",
        ) from None
    timer.check()
    return Response(status_code=204)


@router.put("/backup/offsite", status_code=204)
def set_offsite(body: OffsiteRequest, _: HodDepartment, db: Db):
    service.set_offsite(db, OffsiteSettings(body.url, body.bucket.strip(), body.key.strip()))
    return Response(status_code=204)


@router.delete("/backup/offsite", status_code=204)
def remove_offsite(_: HodDepartment, db: Db):
    service.remove_offsite(db)
    return Response(status_code=204)


@router.get("/backup/recovery-key")
def get_recovery_key(_: HodDepartment, db: Db):
    return {"recovery_key": service.recovery_key(db)}


@router.post("/backups", status_code=201)
def back_up_now(_: HodDepartment, timer: Annotated[BackupTimer, Depends(get_backup_timer)]):
    try:
        return _backup_json(timer.back_up_now())
    except service.NotSetUp:
        raise HTTPException(409, "Choose the Backup Drive's folder first, then back up") from None
    except service.DriveMissing:
        raise HTTPException(409, DRIVE_MISSING) from None
    except service.WriteFailed:
        raise HTTPException(
            409,
            "The backup couldn't be written to the Backup Drive. Check it isn't full or"
            " write-protected, then try again",
        ) from None


@router.post("/restore", status_code=201)
async def restore(
    request: Request,
    db: Db,
    recovery_key: Annotated[str, Header(alias="X-Recovery-Key")] = "",
):
    """A backup file's bytes, opened with the Recovery Key, onto a machine not set up yet."""
    content = await request.body()
    if len(content) > MAX_BACKUP:
        raise HTTPException(413, "That file is too large to be a backup")
    try:
        service.restore(db, content, recovery_key)
    except machine.AlreadySetUp:
        raise HTTPException(
            409, "This machine is already set up. Restore a backup only onto a fresh Central PC"
        ) from None
    except service.NotABackup:
        raise HTTPException(
            422, "That file isn't an NKFI Attendance backup. Choose a .nkfibackup file"
        ) from None
    except service.WrongRecoveryKey:
        raise HTTPException(
            422,
            "The Recovery Key doesn't open this backup. Check each group of the key, or try"
            " another backup in case this one is damaged",
        ) from None
    except service.NewerVersion:
        raise HTTPException(
            422,
            "This backup was made by a newer version of NKFI Attendance. Install that version,"
            " then restore",
        ) from None
    except service.NotFromACentralPc:
        raise HTTPException(422, "That backup isn't from a Central PC") from None
    return {"role": machine.CENTRAL_PC}
