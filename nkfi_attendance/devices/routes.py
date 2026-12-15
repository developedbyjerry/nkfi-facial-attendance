from __future__ import annotations

import base64
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from nkfi_attendance.access.service import Access
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import (
    current_department,
    get_access,
    get_clock,
    get_db,
    get_key_store,
    get_scrypt_cost,
    require_capture_device,
)
from nkfi_attendance.devices import service
from nkfi_attendance.devices.keystore import KeyStore
from nkfi_attendance.devices.models import KeyInstallRequest, RegistrationRequest
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Lecturer

router = APIRouter(prefix="/api", tags=["devices"])

HodDepartment = Annotated[str, Depends(current_department)]
Db = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]
Store = Annotated[KeyStore, Depends(get_key_store)]
OnCaptureDevice = [Depends(require_capture_device)]

MAX_PACK = 64 * 1024 * 1024
NOT_YOURS = (
    "That isn't one of your Department's Lecturers or Capture Devices. Go back and choose again"
)


def lecturer_json(lecturer: Lecturer) -> dict[str, object]:
    return {"id": lecturer.id, "name": lecturer.name}


def device_json(device: service.CaptureDevice) -> dict[str, object]:
    return {
        "id": device.id,
        "name": device.name,
        "lecturer": lecturer_json(device.lecturer),
        "registered_at": device.registered_at.isoformat(),
        "revoked_at": device.revoked_at.isoformat() if device.revoked_at else None,
        "packs_built": device.packs_built,
    }


def summary_json(pack: service.PackSummary) -> dict[str, object]:
    return {
        "version": pack.version,
        "built_at": pack.built_at.isoformat(),
        "loaded_at": pack.loaded_at.isoformat(),
        "courses": [
            {"code": c.code, "title": c.title, "semester": c.semester, "students": c.students}
            for c in pack.courses
        ],
        "students": pack.students,
        "enrolled": pack.enrolled,
    }


# --- The Device Registry, on the Central PC --------------------------------------------


@router.get("/capture-devices")
def list_devices(department: HodDepartment, db: Db):
    return [device_json(d) for d in service.list_devices(db, department)]


@router.post("/capture-devices", status_code=201)
def register_device(
    body: RegistrationRequest,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
    code_cost: Annotated[int, Depends(get_scrypt_cost)],
):
    try:
        registration = service.register(
            db, department, body.lecturer_id, body.name, clock.now(), code_cost
        )
    except directory.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    return {
        **device_json(registration.device),
        "code": registration.key_code,
        "key_file": base64.b64encode(registration.key_file).decode(),
    }


@router.post("/capture-devices/{device_id}/revoke", status_code=204)
def revoke_device(device_id: int, department: HodDepartment, db: Db, clock: ClockDep):
    try:
        service.revoke(db, department, device_id, clock.now())
    except directory.NotFound:
        raise HTTPException(404, NOT_YOURS) from None


@router.post("/capture-devices/{device_id}/capture-packs", status_code=201)
def build_pack(
    device_id: int,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
    access: Annotated[Access, Depends(get_access)],
):
    try:
        pack = service.build_pack(db, access, department, device_id, clock.now())
    except directory.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    except service.Revoked as error:
        raise HTTPException(
            409,
            f"This Capture Device was revoked on {error.revoked_at:%d %B %Y}, so it gets no"
            " more Capture Packs. Register the laptop again to give it a new Device Key",
        ) from None
    return Response(
        pack.content,
        status_code=201,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="capture-pack-{device_id}.nkfipack"',
            # What the pack holds, so the screen can say plainly when it holds no Courses.
            "X-Capture-Pack-Courses": str(pack.courses),
            "X-Capture-Pack-Students": str(pack.students),
        },
    )


# --- On the Capture Device -------------------------------------------------------------


@router.get("/device", dependencies=OnCaptureDevice)
def this_device(db: Db):
    device = service.this_device(db)
    if device is None:
        return None
    return {
        "device_name": device.name,
        "lecturer": lecturer_json(device.lecturer),
        "department": device.department,
        "capture_pack": summary_json(device.capture_pack) if device.capture_pack else None,
    }


@router.post("/device-key", status_code=201, dependencies=OnCaptureDevice)
def install_key(body: KeyInstallRequest, db: Db, store: Store, clock: ClockDep):
    try:
        device = service.install_key(db, store, body.key_file, body.code, clock.now())
    except service.NotAKeyFile:
        raise HTTPException(
            422,
            "That file isn't a Device Key File. Choose the file the Central PC saved when"
            " this laptop was registered",
        ) from None
    except service.WrongKeyCode:
        raise HTTPException(
            422,
            "That code doesn't open this Device Key File. Type the code the Central PC"
            " showed when the laptop was registered",
        ) from None
    return {"device_name": device.name}


@router.put("/capture-pack", dependencies=OnCaptureDevice)
async def load_pack(request: Request, db: Db, store: Store, clock: ClockDep):
    pack = await request.body()
    if len(pack) > MAX_PACK:
        raise HTTPException(413, "That file is too large to be a Capture Pack")
    try:
        summary = service.load_pack(db, store, pack, clock.now())
    except service.NoDeviceKey:
        raise HTTPException(
            409, "Install this laptop's Device Key first, then load its Capture Pack"
        ) from None
    except service.KeyUnreadable:
        raise HTTPException(
            409,
            "Windows won't unlock this laptop's Device Key for this Windows account. Ask the"
            " HOD to register the laptop again, then install the new Device Key",
        ) from None
    except service.DamagedPack:
        raise HTTPException(
            422,
            "This Capture Pack is damaged or isn't a Capture Pack."
            " Copy it from the Central PC again",
        ) from None
    except service.PackForAnotherDevice:
        raise HTTPException(
            422, "This Capture Pack was made for another laptop. Ask the HOD for this laptop's pack"
        ) from None
    except service.OlderPack as error:
        raise HTTPException(
            409,
            f"This Capture Pack is older than the one already loaded (version"
            f" {error.loaded_version}). Load the newest pack from the Central PC",
        ) from None
    return summary_json(summary)
