"""FastAPI dependencies. Tests swap the clock and Face Engine via app.dependency_overrides."""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from nkfi_attendance.access.service import Access
from nkfi_attendance.backup.service import BackupTimer
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.devices import service as devices
from nkfi_attendance.devices.keystore import KeyStore
from nkfi_attendance.devices.service import OpenedPacks, PackContents
from nkfi_attendance.enrollment.service import EnrollmentRules
from nkfi_attendance.face.engine import FaceEngine
from nkfi_attendance.face.liveness import LivenessChecks
from nkfi_attendance.face.matcher import MatchRules
from nkfi_attendance.machine import service as machine

_bearer = HTTPBearer(auto_error=False)

KEY_UNREADABLE = (
    "Windows won't unlock this laptop's Device Key for this Windows account. Ask the HOD to"
    " register the laptop again, then install the new Device Key"
)


def get_clock(request: Request) -> Clock:
    return request.app.state.clock


def get_face_engine(request: Request) -> FaceEngine:
    return request.app.state.face_engine


def get_enrollment_rules(request: Request) -> EnrollmentRules:
    return request.app.state.enrollment_rules


def get_match_rules(request: Request) -> MatchRules:
    return request.app.state.match_rules


def get_liveness_checks(request: Request) -> LivenessChecks:
    return request.app.state.liveness_checks


def get_sheet_fonts(request: Request) -> Path | None:
    """Where the PDF Attendance Sheets' font comes from: None for the built-in Helvetica."""
    return request.app.state.sheet_fonts


def get_backup_timer(request: Request) -> BackupTimer:
    return request.app.state.backup_timer


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_scrypt_cost(request: Request) -> int:
    return request.app.state.scrypt_cost


def get_key_store(request: Request) -> KeyStore:
    return request.app.state.key_store


def loaded_pack(
    request: Request,
    db: Database = Depends(get_db),
    store: KeyStore = Depends(get_key_store),
) -> PackContents:
    """On a Capture Device: the loaded Capture Pack, opened with the Device Key."""
    packs: OpenedPacks = request.app.state.opened_packs
    try:
        return packs.contents(db, store)
    except devices.NoPack:
        raise HTTPException(
            409, "Load this laptop's Capture Pack first, then open a Class Session"
        ) from None
    except devices.KeyUnreadable:
        raise HTTPException(409, KEY_UNREADABLE) from None


def get_access(
    db: Database = Depends(get_db), scrypt_cost: int = Depends(get_scrypt_cost)
) -> Access:
    return Access(db, scrypt_cost=scrypt_cost)


def get_role(db: Database = Depends(get_db)) -> str | None:
    return machine.get_role(db)


def require_central_pc(role: str | None = Depends(get_role)) -> None:
    if role == machine.CAPTURE_DEVICE:
        raise HTTPException(
            409, "This laptop is a Capture Device. Do this on the Central PC instead"
        )
    if role != machine.CENTRAL_PC:
        raise HTTPException(409, "This machine has not been set up as the Central PC")


def require_capture_device(role: str | None = Depends(get_role)) -> None:
    if role == machine.CENTRAL_PC:
        raise HTTPException(
            409, "This machine is the Central PC. Do this on the Lecturer's Capture Device"
        )
    if role != machine.CAPTURE_DEVICE:
        raise HTTPException(409, "This machine has not been set up as a Capture Device")


def get_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if credentials is None:
        raise HTTPException(401, "Log in first")
    return credentials.credentials


def current_department(
    _: None = Depends(require_central_pc),
    token: str = Depends(get_token),
    access: Access = Depends(get_access),
    clock: Clock = Depends(get_clock),
) -> str:
    """The Department code of the logged-in HOD."""
    department = access.department_for(token, clock.now())
    if department is None:
        raise HTTPException(401, "Your login has ended. Log in again")
    return department


def own_department(code: str, department: str = Depends(current_department)) -> str:
    """Allow access to `code` only for that Department's own HOD."""
    if code != department:
        raise HTTPException(403, "You can only manage your own Department")
    return code


NOT_IN_YOUR_DEPARTMENT = (
    "That isn't in your Department's records, or the Semester doesn't run that Course."
    " Go back and choose again"
)


def not_found() -> HTTPException:
    """A record outside the HOD's Department answers as if it doesn't exist."""
    return HTTPException(404, NOT_IN_YOUR_DEPARTMENT)
