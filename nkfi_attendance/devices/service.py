"""Capture Devices and Capture Packs (ADR-0003).

On the Central PC, the Device Registry: an HOD registers a Lecturer's laptop, which gets its
own Device Key, handed over as a Device Key File sealed with a one-time Key Code, and can
revoke it. The HOD then builds that laptop's Capture Pack: the Lecturer's Courses in
Semesters not yet ended, their Course Registrations, and the registered Students' face data,
all encrypted with a key only that laptop holds.

On a Capture Device: installing the Device Key, loading Capture Packs (newest wins), and
opening the loaded pack for Class Sessions.
"""

from __future__ import annotations

import base64
import binascii
import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from nkfi_attendance.access.service import Access
from nkfi_attendance.db.database import Database
from nkfi_attendance.devices import crypto
from nkfi_attendance.devices.keystore import KeyStore
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Lecturer
from nkfi_attendance.enrollment import service as enrollment
from nkfi_attendance.face.vectors import from_bytes
from nkfi_attendance.timetable import service as timetable

KEY_FILE_FORMAT = "nkfi-device-key/1"
PACK_FORMAT = "nkfi-capture-pack/1"


class Revoked(Exception):
    def __init__(self, revoked_at: datetime) -> None:
        self.revoked_at = revoked_at


class NotAKeyFile(Exception):
    pass


class WrongKeyCode(Exception):
    pass


class NoDeviceKey(Exception):
    pass


class KeyUnreadable(Exception):
    """Windows won't unseal the Device Key, e.g. after the Windows account was reset."""


class DamagedPack(Exception):
    pass


class PackForAnotherDevice(Exception):
    pass


class NoPack(Exception):
    pass


class OlderPack(Exception):
    def __init__(self, loaded_version: int) -> None:
        self.loaded_version = loaded_version


# --- The Device Registry, on the Central PC --------------------------------------------


@dataclass(frozen=True)
class CaptureDevice:
    id: int
    name: str
    lecturer: Lecturer
    registered_at: datetime
    revoked_at: datetime | None
    packs_built: int


@dataclass(frozen=True)
class Registration:
    device: CaptureDevice
    key_code: str  # shown to the HOD once, never stored
    key_file: bytes


def register(
    db: Database, department: str, lecturer_id: int, name: str, now: datetime, code_cost: int
) -> Registration:
    lecturer = directory.own_lecturer(db, department, lecturer_id)
    device_key = crypto.new_device_key()
    with db.connect() as conn:
        device_id: int = conn.execute(
            "INSERT INTO capture_devices (department, lecturer_id, name, device_key,"
            " registered_at) VALUES (?, ?, ?, ?, ?) RETURNING id",
            (department, lecturer.id, name, device_key, now.isoformat()),
        ).fetchone()["id"]
    code = crypto.new_key_code()
    salt, nonce, sealed = crypto.seal_with_code(device_key, code, code_cost)
    key_file = {
        "format": KEY_FILE_FORMAT,
        "device_id": device_id,
        "device_name": name,
        "lecturer": _lecturer(lecturer),
        "department": department,
        "code_cost": code_cost,
        "salt": _b64(salt),
        "nonce": _b64(nonce),
        "sealed_key": _b64(sealed),
    }
    device = CaptureDevice(device_id, name, lecturer, now, None, 0)
    return Registration(device, code, json.dumps(key_file, indent=1).encode())


def list_devices(db: Database, department: str) -> list[CaptureDevice]:
    lecturers = {lecturer.id: lecturer for lecturer in directory.list_lecturers(db, department)}
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM capture_devices WHERE department = ?"
            " ORDER BY revoked_at IS NOT NULL, name",
            (department,),
        ).fetchall()
    return [_device(r, lecturers[r["lecturer_id"]]) for r in rows]


def revoke(db: Database, department: str, device_id: int, now: datetime) -> None:
    """Revoke the device for good; revoking it again keeps the first time."""
    with db.connect() as conn:
        _own_device(conn, department, device_id)
        conn.execute(
            "UPDATE capture_devices SET revoked_at = COALESCE(revoked_at, ?) WHERE id = ?",
            (now.isoformat(), device_id),
        )


@dataclass(frozen=True)
class BuiltPack:
    """A Capture Pack's file, and how much it holds: so the HOD hears of an empty one."""

    content: bytes
    courses: int
    students: int


def build_pack(
    db: Database, access: Access, department: str, device_id: int, now: datetime
) -> BuiltPack:
    """The device's next Capture Pack: a plain header and an encrypted body."""
    with db.connect() as conn:
        row = _own_device(conn, department, device_id)
    device = _device(row, directory.own_lecturer(db, department, row["lecturer_id"]))
    if device.revoked_at is not None:
        raise Revoked(device.revoked_at)
    taught = directory.courses_taught_by(db, department, device.lecturer.id, now.date())
    body = _pack_body(db, department, device.lecturer, taught)
    # So the laptop can check the Lecturer PIN offline. Only its salted hash travels, inside
    # the encryption; a PIN changed later reaches the laptop with its next pack.
    body["lecturer_pin_hash"] = access.lecturer_pin_hash(device.lecturer.id)
    with db.connect() as conn:
        version: int = conn.execute(
            "UPDATE capture_devices SET packs_built = packs_built + 1 WHERE id = ?"
            " RETURNING packs_built",
            (device_id,),
        ).fetchone()["packs_built"]
    header = {
        "format": PACK_FORMAT,
        "device_id": device_id,
        "version": version,
        "built_at": now.isoformat(),
    }
    key = crypto.pack_key(row["device_key"])
    nonce, ciphertext = crypto.seal(key, json.dumps(body).encode(), _canonical(header))
    content = json.dumps({**header, "nonce": _b64(nonce), "ciphertext": _b64(ciphertext)})
    students = {s.id for t in taught for s in t.students}
    return BuiltPack(content.encode(), len(taught), len(students))


def _pack_body(
    db: Database, department: str, lecturer: Lecturer, taught: list[directory.TaughtCourse]
) -> dict[str, object]:
    """Everything the laptop will need: the Lecturer's Courses in Semesters not yet ended
    (`taught`), the Students registered on them, and those Students' face data."""
    students = {s.id: s for t in taught for s in t.students}
    faces = enrollment.face_data(db, students)

    def face_fields(student_id: int) -> dict[str, object]:
        face = faces.get(student_id)
        return {
            "photo": _b64(face.photo) if face else None,
            "vectors": [
                {"model_version": v.model_version, "vector": _b64(v.vector)}
                for v in (face.vectors if face else ())
            ],
        }

    return {
        "department": department,
        "lecturer": _lecturer(lecturer),
        "courses": [
            {
                "semester": {
                    "id": t.semester.id,
                    "name": t.semester.name,
                    "starts_on": t.semester.starts_on.isoformat(),
                    "ends_on": t.semester.ends_on.isoformat(),
                },
                "course": {
                    "id": t.course.id,
                    "code": t.course.code,
                    "title": t.course.title,
                    "level": t.course.level,
                },
                "students": [s.id for s in t.students],
                "lecture_slots": [
                    {
                        "day": slot.times.day,
                        "starts_at": slot.times.starts_at,
                        "ends_at": slot.times.ends_at,
                    }
                    for slot in timetable.course_slots(db, t.semester.id, t.course.id)
                ],
            }
            for t in taught
        ],
        "students": [
            {
                "id": s.id,
                "matric_number": s.matric_number,
                "name": s.name,
                "department": s.department,
                "level": s.level,
                **face_fields(s.id),
            }
            for s in students.values()
        ],
    }


class BadSignature(Exception):
    """Not signed by the Capture Device's key: changed after it was signed."""


def check_session_file(
    db: Database, department: str, device_id: int, content: bytes, signature: str
) -> CaptureDevice:
    """The Department's Capture Device whose Device Key signed `content`. Raise
    directory.NotFound for a device not in the Department's Device Registry, BadSignature
    when the signature doesn't match. Revoked or not is the caller's to judge."""
    with db.connect() as conn:
        row = _own_device(conn, department, device_id)
    if not crypto.signed_by(crypto.session_file_key(row["device_key"]), content, signature):
        raise BadSignature
    return _device(row, directory.own_lecturer(db, department, row["lecturer_id"]))


def _own_device(conn: sqlite3.Connection, department: str, device_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM capture_devices WHERE id = ? AND department = ?", (device_id, department)
    ).fetchone()
    if row is None:
        raise directory.NotFound
    return row


def _device(row: sqlite3.Row, lecturer: Lecturer) -> CaptureDevice:
    return CaptureDevice(
        row["id"],
        row["name"],
        lecturer,
        datetime.fromisoformat(row["registered_at"]),
        datetime.fromisoformat(row["revoked_at"]) if row["revoked_at"] else None,
        row["packs_built"],
    )


def _lecturer(lecturer: Lecturer) -> dict[str, object]:
    return {"id": lecturer.id, "name": lecturer.name}


# --- On the Capture Device -------------------------------------------------------------


@dataclass(frozen=True)
class PackCourse:
    code: str
    title: str
    semester: str
    students: int


@dataclass(frozen=True)
class PackSummary:
    """What a loaded Capture Pack holds, without its Students or face data."""

    version: int
    built_at: datetime
    loaded_at: datetime
    courses: tuple[PackCourse, ...]
    students: int
    enrolled: int


@dataclass(frozen=True)
class ThisDevice:
    device_id: int
    name: str
    lecturer: Lecturer
    department: str
    capture_pack: PackSummary | None


def install_key(
    db: Database, store: KeyStore, key_file: bytes, code: str, now: datetime
) -> ThisDevice:
    """Open the Device Key File with its Key Code and keep the key, sealed by `store`.
    A laptop registered again takes its new key, and drops the pack the old key opened."""
    try:
        fields = json.loads(key_file)
        if fields["format"] != KEY_FILE_FORMAT:
            raise NotAKeyFile
        device_key = crypto.open_with_code(
            _unb64(fields["salt"]),
            _unb64(fields["nonce"]),
            _unb64(fields["sealed_key"]),
            code,
            int(fields["code_cost"]),
        )
        device = ThisDevice(
            int(fields["device_id"]),
            str(fields["device_name"]),
            Lecturer(int(fields["lecturer"]["id"]), str(fields["lecturer"]["name"])),
            str(fields["department"]),
            capture_pack=None,
        )
    except crypto.Unreadable:
        raise WrongKeyCode from None
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise NotAKeyFile from None
    with db.connect() as conn:
        conn.execute("DELETE FROM loaded_capture_pack")
        conn.execute(
            "INSERT OR REPLACE INTO this_device (one, device_id, name, lecturer_id, lecturer_name,"
            " department, sealed_key, installed_at) VALUES (1, ?, ?, ?, ?, ?, ?, ?)",
            (
                device.device_id,
                device.name,
                device.lecturer.id,
                device.lecturer.name,
                device.department,
                store.protect(device_key),
                now.isoformat(),
            ),
        )
    return device


def this_device(db: Database) -> ThisDevice | None:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM this_device").fetchone()
        pack = conn.execute(_LOADED_PACK).fetchone()
    if row is None:
        return None
    return ThisDevice(
        row["device_id"],
        row["name"],
        Lecturer(row["lecturer_id"], row["lecturer_name"]),
        row["department"],
        _summary(pack) if pack else None,
    )


def this_device_id(db: Database) -> int:
    """Raise NoDeviceKey until the Device Key is installed."""
    with db.connect() as conn:
        me = conn.execute("SELECT device_id FROM this_device").fetchone()
    if me is None:
        raise NoDeviceKey
    return me["device_id"]


def sign_session_file(db: Database, store: KeyStore, content: bytes) -> str:
    """Sign a Session File's content with this laptop's Device Key."""
    with db.connect() as conn:
        me = conn.execute("SELECT sealed_key FROM this_device").fetchone()
    if me is None:
        raise NoDeviceKey
    try:
        device_key = store.unprotect(me["sealed_key"])
    except OSError:
        raise KeyUnreadable from None
    return crypto.sign(crypto.session_file_key(device_key), content)


def load_pack(db: Database, store: KeyStore, pack: bytes, now: datetime) -> PackSummary:
    """Check and keep a Capture Pack, still encrypted. A newer pack replaces the loaded one;
    loading the same one again changes nothing; an older one is refused."""
    with db.connect() as conn:
        me = conn.execute("SELECT device_id, sealed_key FROM this_device").fetchone()
        loaded = conn.execute(_LOADED_PACK).fetchone()
    if me is None:
        raise NoDeviceKey
    try:
        envelope = json.loads(pack)
        header = {k: envelope[k] for k in ("format", "device_id", "version", "built_at")}
        if header["format"] != PACK_FORMAT:
            raise DamagedPack
        nonce, ciphertext = _unb64(envelope["nonce"]), _unb64(envelope["ciphertext"])
        version, built_at = int(header["version"]), datetime.fromisoformat(header["built_at"])
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise DamagedPack from None
    if header["device_id"] != me["device_id"]:
        raise PackForAnotherDevice
    try:
        device_key = store.unprotect(me["sealed_key"])
    except OSError:
        raise KeyUnreadable from None
    key = crypto.pack_key(device_key)
    try:
        body = json.loads(crypto.unseal(key, nonce, ciphertext, _canonical(header)))
    except crypto.Unreadable:
        raise DamagedPack from None
    if loaded and version < loaded["version"]:
        raise OlderPack(loaded["version"])
    if loaded and version == loaded["version"]:
        return _summary(loaded)
    summary = {
        "courses": [
            {
                "code": c["course"]["code"],
                "title": c["course"]["title"],
                "semester": c["semester"]["name"],
                "students": len(c["students"]),
            }
            for c in body["courses"]
        ],
        "students": len(body["students"]),
        "enrolled": sum(1 for s in body["students"] if s["vectors"]),
    }
    with db.connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO loaded_capture_pack"
            " (one, version, built_at, pack, summary, loaded_at) VALUES (1, ?, ?, ?, ?, ?)",
            (version, built_at.isoformat(), bytes(pack), json.dumps(summary), now.isoformat()),
        )
        row = conn.execute(_LOADED_PACK).fetchone()
    return _summary(row)


_LOADED_PACK = "SELECT version, built_at, loaded_at, summary FROM loaded_capture_pack"


@dataclass(frozen=True)
class PackVector:
    model_version: str
    vector: tuple[float, ...]


@dataclass(frozen=True)
class PackStudent:
    id: int
    matric_number: str
    name: str
    photo: bytes | None
    vectors: tuple[PackVector, ...]


@dataclass(frozen=True)
class PackSlot:
    """A weekly Lecture Slot: a day, monday to saturday, and the laptop's wall-clock times."""

    day: str
    starts_at: str  # HH:MM
    ends_at: str


@dataclass(frozen=True)
class PackCourseRun:
    """One Course the Lecturer teaches in one Semester, the Students registered on it and
    its Lecture Slots."""

    semester_id: int
    semester_name: str
    starts_on: date
    ends_on: date
    course_id: int
    code: str
    title: str
    student_ids: tuple[int, ...]
    lecture_slots: tuple[PackSlot, ...]


@dataclass(frozen=True)
class PackContents:
    """What the loaded Capture Pack holds, opened with the Device Key."""

    lecturer: Lecturer
    lecturer_pin_hash: str
    courses: tuple[PackCourseRun, ...]
    students: dict[int, PackStudent]


class OpenedPacks:
    """Keeps the loaded Capture Pack, once opened, in memory: opening it again for every
    camera frame would be too slow on a Core i3. One per app, made by create_app."""

    def __init__(self) -> None:
        self._opened: tuple[tuple[int, int], PackContents] | None = None

    def contents(self, db: Database, store: KeyStore) -> PackContents:
        """Raise NoPack until a Capture Pack is loaded, KeyUnreadable if Windows won't
        unseal the Device Key."""
        with db.connect() as conn:
            row = conn.execute(
                "SELECT d.device_id, d.sealed_key, p.version, p.pack"
                " FROM this_device d JOIN loaded_capture_pack p"
            ).fetchone()
        if row is None:
            raise NoPack
        which = (row["device_id"], row["version"])
        if self._opened is None or self._opened[0] != which:
            self._opened = (which, _open(row["pack"], row["sealed_key"], store))
        return self._opened[1]


def _open(pack: bytes, sealed_key: bytes, store: KeyStore) -> PackContents:
    try:
        device_key = store.unprotect(sealed_key)
    except OSError:
        raise KeyUnreadable from None
    envelope = json.loads(pack)
    header = {k: envelope[k] for k in ("format", "device_id", "version", "built_at")}
    body = json.loads(
        crypto.unseal(
            crypto.pack_key(device_key),
            _unb64(envelope["nonce"]),
            _unb64(envelope["ciphertext"]),
            _canonical(header),
        )
    )
    return PackContents(
        Lecturer(body["lecturer"]["id"], body["lecturer"]["name"]),
        body["lecturer_pin_hash"],
        tuple(
            PackCourseRun(
                c["semester"]["id"],
                c["semester"]["name"],
                date.fromisoformat(c["semester"]["starts_on"]),
                date.fromisoformat(c["semester"]["ends_on"]),
                c["course"]["id"],
                c["course"]["code"],
                c["course"]["title"],
                tuple(c["students"]),
                tuple(
                    PackSlot(s["day"], s["starts_at"], s["ends_at"])
                    for s in c.get("lecture_slots", [])  # none in packs built before #28
                ),
            )
            for c in body["courses"]
        ),
        {
            s["id"]: PackStudent(
                s["id"],
                s["matric_number"],
                s["name"],
                _unb64(s["photo"]) if s["photo"] else None,
                tuple(
                    PackVector(v["model_version"], from_bytes(_unb64(v["vector"])))
                    for v in s["vectors"]
                ),
            )
            for s in body["students"]
        },
    )


def _summary(row: sqlite3.Row) -> PackSummary:
    summary = json.loads(row["summary"])
    return PackSummary(
        row["version"],
        datetime.fromisoformat(row["built_at"]),
        datetime.fromisoformat(row["loaded_at"]),
        tuple(PackCourse(**c) for c in summary["courses"]),
        summary["students"],
        summary["enrolled"],
    )


def _canonical(header: dict[str, object]) -> bytes:
    return json.dumps(header, sort_keys=True, separators=(",", ":")).encode()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _unb64(text: str) -> bytes:
    return base64.b64decode(text, validate=True)
