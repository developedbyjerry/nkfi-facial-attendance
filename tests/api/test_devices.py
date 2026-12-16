"""Capture Devices and Capture Packs (#8): one Central PC and one or two laptops, in-process."""

from __future__ import annotations

import base64
import json
import re
import sys

import pytest
from fastapi.testclient import TestClient

from nkfi_attendance.devices import crypto
from nkfi_attendance.face.engine import FaceObservation
from tests.conftest import TEST_SCRYPT_COST, hod_of, login

CURRENT_SEMESTER = {"name": "2026/2027 First", "starts_on": "2026-10-05", "ends_on": "2027-02-26"}
NEXT_SEMESTER = {"name": "2026/2027 Second", "starts_on": "2027-03-15", "ends_on": "2027-07-30"}
PAST_SEMESTER = {"name": "2025/2026 Second", "starts_on": "2026-03-16", "ends_on": "2026-07-31"}


def post(client: TestClient, path: str, body: object, hod: dict[str, str]) -> dict:
    r = client.post(path, json=body, headers=hod)
    assert r.status_code == 201, r.text
    return r.json()


def add_lecturer(client, hod, name: str) -> int:
    return post(client, "/api/lecturers", {"name": name, "pin": "5170"}, hod)["id"]


def add_student(client, hod, matric: str, name: str) -> int:
    body = {"matric_number": matric, "name": name, "level": "ND I"}
    return post(client, "/api/students", body, hod)["id"]


def run_course(client, hod, semester: int, code: str, lecturer: int, students: list[int]) -> int:
    """Add a Course to a Semester, give it its Lecturer and register Students on it."""
    course = post(client, "/api/courses", {"code": code, "title": code, "level": "ND I"}, hod)["id"]
    base = f"/api/semesters/{semester}/courses/{course}"
    assert client.put(base, headers=hod).status_code == 204
    r = client.put(f"{base}/lecturer", json={"lecturer_id": lecturer}, headers=hod)
    assert r.status_code == 204
    for student in students:
        assert client.put(f"{base}/registrations/{student}", headers=hod).status_code == 204
    return course


def register_device(client, hod, lecturer: int, name: str = "Dr Okafor's laptop") -> dict:
    return post(client, "/api/capture-devices", {"lecturer_id": lecturer, "name": name}, hod)


def install_key(device: TestClient, registration: dict, code: str | None = None):
    body = {"key_file": registration["key_file"], "code": code or registration["code"]}
    return device.post("/api/device-key", json=body)


def build_pack(client, hod, device_id: int) -> bytes:
    r = client.post(f"/api/capture-devices/{device_id}/capture-packs", headers=hod)
    assert r.status_code == 201, r.text
    assert r.headers["content-type"] == "application/octet-stream"
    return r.content


def load_pack(device: TestClient, pack: bytes):
    return device.put(
        "/api/capture-pack", content=pack, headers={"Content-Type": "application/octet-stream"}
    )


@pytest.fixture
def okafor(central_pc, hod) -> int:
    return add_lecturer(central_pc, hod, "Dr Chinedu Okafor")


@pytest.fixture
def class_of_okafor(central_pc, hod, okafor, face_engine) -> dict[str, int]:
    """COM 111 this Semester, taught by Dr Okafor to Ngozi (enrolled) and Ibrahim (not);
    COM 112, taught by Mrs Bello to Tolu."""
    semester = post(central_pc, "/api/semesters", CURRENT_SEMESTER, hod)["id"]
    ngozi = add_student(central_pc, hod, "ND/CS/24/001", "Ngozi Eze")
    ibrahim = add_student(central_pc, hod, "ND/CS/24/002", "Ibrahim Sani")
    tolu = add_student(central_pc, hod, "ND/CS/24/003", "Tolu Adeyemi")
    run_course(central_pc, hod, semester, "COM 111", okafor, [ngozi, ibrahim])
    bello = add_lecturer(central_pc, hod, "Mrs Amina Bello")
    run_course(central_pc, hod, semester, "COM 112", bello, [tolu])
    for n in (1, 2, 3):
        face_engine.script(
            f"ngozi-{n}",
            FaceObservation(
                found=True,
                model_version="fake-1",
                box=(0, 0, 200, 240),
                score=0.95,
                sharpness=500,
                vector=(1.0, 0.0, float(n), 0.0),
            ),
        )
    snapshots = [base64.b64encode(f"ngozi-{n}".encode()).decode() for n in (1, 2, 3)]
    r = central_pc.put(
        f"/api/students/{ngozi}/face-enrollment",
        json={"id_card_checked": True, "consent_given": True, "snapshots": snapshots},
        headers=hod,
    )
    assert r.status_code == 201, r.text
    return {"semester": semester, "ngozi": ngozi, "ibrahim": ibrahim, "tolu": tolu}


@pytest.fixture
def okafors_laptop(central_pc, hod, okafor, capture_device) -> dict:
    registration = register_device(central_pc, hod, okafor)
    assert install_key(capture_device, registration).status_code == 201
    return registration


# --- Roles ---------------------------------------------------------------------------


def test_a_machine_can_be_set_up_as_a_capture_device(capture_device):
    assert capture_device.get("/api/setup").json() == {"configured": True, "role": "capture_device"}


def test_a_capture_device_cannot_add_students_or_enroll_faces(capture_device):
    student = {"matric_number": "ND/CS/24/009", "name": "Ada Obi", "level": "ND I"}
    enrollment = {"id_card_checked": True, "consent_given": True, "snapshots": []}

    for r in (
        capture_device.post("/api/students", json=student),
        capture_device.put("/api/students/1/face-enrollment", json=enrollment),
    ):
        assert r.status_code == 409
        assert "Central PC" in r.json()["detail"]


# --- Registering and revoking ---------------------------------------------------------


def test_hod_registers_a_lecturers_laptop_and_gets_a_key_file_and_code(central_pc, hod, okafor):
    registration = register_device(central_pc, hod, okafor)

    assert re.fullmatch(r"[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}", registration["code"])
    key_file = json.loads(base64.b64decode(registration["key_file"]))
    assert key_file["device_name"] == "Dr Okafor's laptop"
    assert key_file["lecturer"] == {"id": okafor, "name": "Dr Chinedu Okafor"}
    [device] = central_pc.get("/api/capture-devices", headers=hod).json()
    assert device["name"] == "Dr Okafor's laptop"
    assert device["lecturer"] == {"id": okafor, "name": "Dr Chinedu Okafor"}
    assert device["registered_at"] == "2027-01-11T08:00:00+00:00"
    assert device["revoked_at"] is None
    assert "code" not in device and "key_file" not in device  # shown once, never again


def test_each_registration_gets_its_own_code(central_pc, hod, okafor):
    first = register_device(central_pc, hod, okafor, "Laptop one")
    second = register_device(central_pc, hod, okafor, "Laptop two")
    assert first["code"] != second["code"]


def test_hods_register_devices_only_for_their_own_lecturers(central_pc, hod, okafor):
    r = central_pc.post(
        "/api/capture-devices",
        json={"lecturer_id": okafor, "name": "Borrowed laptop"},
        headers=hod_of(central_pc, "EE"),
    )
    assert r.status_code == 404
    assert central_pc.get("/api/capture-devices", headers=hod_of(central_pc, "EE")).json() == []


def test_hod_revokes_a_device_and_it_gets_no_more_capture_packs(central_pc, hod, okafor, clock):
    device = register_device(central_pc, hod, okafor)
    clock.advance(hours=2)

    assert (
        central_pc.post(f"/api/capture-devices/{device['id']}/revoke", headers=hod).status_code
        == 204
    )

    [listed] = central_pc.get("/api/capture-devices", headers=hod).json()
    assert listed["revoked_at"] == "2027-01-11T10:00:00+00:00"
    r = central_pc.post(f"/api/capture-devices/{device['id']}/capture-packs", headers=hod)
    assert r.status_code == 409
    assert "revoked" in r.json()["detail"]


# --- Installing the Device Key on the laptop ------------------------------------------------


def test_a_capture_device_installs_its_key_with_the_one_time_code(
    central_pc, hod, okafor, capture_device
):
    registration = register_device(central_pc, hod, okafor)

    r = install_key(capture_device, registration)

    assert r.status_code == 201, r.text
    assert capture_device.get("/api/device").json() == {
        "device_name": "Dr Okafor's laptop",
        "lecturer": {"id": okafor, "name": "Dr Chinedu Okafor"},
        "department": "CS",
        "capture_pack": None,
    }


def test_the_code_is_accepted_without_the_dash_and_in_lower_case(
    central_pc, hod, okafor, capture_device
):
    registration = register_device(central_pc, hod, okafor)
    code = registration["code"].replace("-", "").lower()
    assert install_key(capture_device, registration, code).status_code == 201


def test_a_wrong_code_does_not_open_the_key_file(central_pc, hod, okafor, capture_device):
    registration = register_device(central_pc, hod, okafor)

    r = install_key(capture_device, registration, "AAAA-AAAA")

    assert r.status_code == 422
    assert "code" in r.json()["detail"]
    assert capture_device.get("/api/device").json() is None


def test_a_laptop_registered_again_takes_its_new_key_and_drops_its_old_pack(
    central_pc, hod, okafor, class_of_okafor, capture_device, okafors_laptop
):
    load_pack(capture_device, build_pack(central_pc, hod, okafors_laptop["id"]))
    central_pc.post(f"/api/capture-devices/{okafors_laptop['id']}/revoke", headers=hod)
    again = register_device(central_pc, hod, okafor, "Dr Okafor's laptop, again")

    assert install_key(capture_device, again).status_code == 201

    device = capture_device.get("/api/device").json()
    assert (device["device_name"], device["capture_pack"]) == ("Dr Okafor's laptop, again", None)
    assert load_pack(capture_device, build_pack(central_pc, hod, again["id"])).status_code == 200


def test_a_device_key_windows_cannot_unlock_asks_for_registration_again(
    central_pc, hod, class_of_okafor, capture_device, okafors_laptop, monkeypatch
):
    from nkfi_attendance.devices.keystore import PlainKeyStore

    def locked(self, sealed):
        raise OSError("DPAPI refused")

    monkeypatch.setattr(PlainKeyStore, "unprotect", locked)

    r = load_pack(capture_device, build_pack(central_pc, hod, okafors_laptop["id"]))

    assert r.status_code == 409
    assert "register" in r.json()["detail"]


def test_the_central_pc_does_not_install_device_keys(central_pc, hod, okafor):
    r = install_key(central_pc, register_device(central_pc, hod, okafor))
    assert r.status_code == 409
    assert "Capture Device" in r.json()["detail"]


# --- Capture Packs --------------------------------------------------------------------------


def test_capture_pack_holds_only_the_lecturers_courses_and_students(
    central_pc, hod, okafor, class_of_okafor, capture_device, okafors_laptop
):
    pack = build_pack(central_pc, hod, okafors_laptop["id"])

    r = load_pack(capture_device, pack)

    assert r.status_code == 200, r.text
    loaded = capture_device.get("/api/device").json()["capture_pack"]
    assert loaded["version"] == 1
    assert loaded["built_at"] == "2027-01-11T08:00:00+00:00"
    assert loaded["courses"] == [
        {"code": "COM 111", "title": "COM 111", "semester": "2026/2027 First", "students": 2}
    ]
    assert loaded["students"] == 2
    assert loaded["enrolled"] == 1


def test_building_a_pack_says_how_many_courses_and_students_it_holds(
    central_pc, hod, class_of_okafor, okafors_laptop
):
    r = central_pc.post(f"/api/capture-devices/{okafors_laptop['id']}/capture-packs", headers=hod)

    assert (r.headers["X-Capture-Pack-Courses"], r.headers["X-Capture-Pack-Students"]) == ("1", "2")


def test_a_pack_for_a_lecturer_without_courses_is_built_but_says_it_holds_none(
    central_pc, hod, okafors_laptop
):
    """Still built: a newer empty pack is how a laptop drops Students it no longer needs."""
    r = central_pc.post(f"/api/capture-devices/{okafors_laptop['id']}/capture-packs", headers=hod)

    assert r.status_code == 201
    assert (r.headers["X-Capture-Pack-Courses"], r.headers["X-Capture-Pack-Students"]) == ("0", "0")


def open_pack(registration: dict, pack: bytes) -> dict:
    """What only the laptop can read: the pack's body, opened with its Device Key."""
    key_file = json.loads(base64.b64decode(registration["key_file"]))
    salt, nonce, sealed = (base64.b64decode(key_file[k]) for k in ("salt", "nonce", "sealed_key"))
    device_key = crypto.open_with_code(salt, nonce, sealed, registration["code"], TEST_SCRYPT_COST)
    envelope = json.loads(pack)
    header = {k: envelope[k] for k in ("format", "device_id", "version", "built_at")}
    body = crypto.unseal(
        crypto.pack_key(device_key),
        base64.b64decode(envelope["nonce"]),
        base64.b64decode(envelope["ciphertext"]),
        json.dumps(header, sort_keys=True, separators=(",", ":")).encode(),
    )
    return json.loads(body)


def test_inside_the_pack_are_only_the_lecturers_students_and_their_faces(
    central_pc, hod, class_of_okafor, okafors_laptop
):
    body = open_pack(okafors_laptop, build_pack(central_pc, hod, okafors_laptop["id"]))

    students = {s["name"]: s for s in body["students"]}
    assert sorted(students) == ["Ibrahim Sani", "Ngozi Eze"]  # not Tolu, Mrs Bello's Student
    assert [c["course"]["code"] for c in body["courses"]] == ["COM 111"]
    assert len(students["Ngozi Eze"]["vectors"]) == 3
    assert students["Ngozi Eze"]["vectors"][0]["model_version"] == "fake-1"
    assert base64.b64decode(students["Ngozi Eze"]["photo"]) == b"ngozi-1"
    assert students["Ibrahim Sani"] | {"photo": None, "vectors": []} == students["Ibrahim Sani"]


def test_a_student_who_has_left_is_left_out_of_later_capture_packs(
    central_pc, hod, class_of_okafor, okafors_laptop
):
    r = central_pc.put(
        f"/api/students/{class_of_okafor['ngozi']}/departure",
        json={"reason": "graduated"},
        headers=hod,
    )
    assert r.status_code == 200, r.text

    body = open_pack(okafors_laptop, build_pack(central_pc, hod, okafors_laptop["id"]))

    assert [s["name"] for s in body["students"]] == ["Ibrahim Sani"]
    assert body["courses"][0]["students"] == [class_of_okafor["ibrahim"]]


def test_a_capture_packs_contents_are_encrypted(central_pc, hod, class_of_okafor, okafors_laptop):
    pack = build_pack(central_pc, hod, okafors_laptop["id"])

    for secret in (b"Ngozi", b"ND/CS/24/001", b"COM 111", b"ngozi-1", base64.b64encode(b"ngozi-1")):
        assert secret not in pack
        assert base64.b64encode(secret) not in pack


def test_semesters_that_have_ended_are_left_out_and_upcoming_ones_kept(
    central_pc, hod, okafor, class_of_okafor, capture_device, okafors_laptop
):
    for semester, code in ((PAST_SEMESTER, "COM 101"), (NEXT_SEMESTER, "COM 121")):
        sid = post(central_pc, "/api/semesters", semester, hod)["id"]
        run_course(central_pc, hod, sid, code, okafor, [class_of_okafor["ngozi"]])

    load_pack(capture_device, build_pack(central_pc, hod, okafors_laptop["id"]))

    courses = capture_device.get("/api/device").json()["capture_pack"]["courses"]
    assert [c["code"] for c in courses] == ["COM 111", "COM 121"]


def test_loading_a_newer_pack_replaces_the_old_one_and_an_older_one_is_refused(
    central_pc, hod, okafor, class_of_okafor, capture_device, okafors_laptop, clock
):
    first = build_pack(central_pc, hod, okafors_laptop["id"])
    load_pack(capture_device, first)
    clock.advance(days=1)
    hod = login(central_pc, "CS", "4821")
    latecomer = add_student(central_pc, hod, "ND/CS/24/004", "Kemi Ajayi")
    course = central_pc.get(
        f"/api/semesters/{class_of_okafor['semester']}/courses", headers=hod
    ).json()[0]["id"]
    central_pc.put(
        f"/api/semesters/{class_of_okafor['semester']}/courses/{course}/registrations/{latecomer}",
        headers=hod,
    )
    second = build_pack(central_pc, hod, okafors_laptop["id"])

    assert load_pack(capture_device, second).status_code == 200
    loaded = capture_device.get("/api/device").json()["capture_pack"]
    assert (loaded["version"], loaded["students"]) == (2, 3)

    r = load_pack(capture_device, first)
    assert r.status_code == 409
    assert "older" in r.json()["detail"]
    assert capture_device.get("/api/device").json()["capture_pack"]["version"] == 2


def test_a_pack_made_for_another_laptop_is_refused(
    central_pc, hod, okafor, class_of_okafor, capture_device, okafors_laptop
):
    other = register_device(central_pc, hod, okafor, "Spare laptop")

    r = load_pack(capture_device, build_pack(central_pc, hod, other["id"]))

    assert r.status_code == 422
    assert "another" in r.json()["detail"]


def test_a_damaged_pack_is_refused(
    central_pc, hod, class_of_okafor, capture_device, okafors_laptop
):
    pack = bytearray(build_pack(central_pc, hod, okafors_laptop["id"]))
    envelope = json.loads(pack)
    ciphertext = bytearray(base64.b64decode(envelope["ciphertext"]))
    ciphertext[10] ^= 0xFF
    envelope["ciphertext"] = base64.b64encode(bytes(ciphertext)).decode()

    r = load_pack(capture_device, json.dumps(envelope).encode())

    assert r.status_code == 422
    assert "damaged" in r.json()["detail"]
    assert capture_device.get("/api/device").json()["capture_pack"] is None


def test_a_pack_needs_the_device_key_first(
    central_pc, hod, okafor, class_of_okafor, capture_device
):
    device = register_device(central_pc, hod, okafor)
    r = load_pack(capture_device, build_pack(central_pc, hod, device["id"]))
    assert r.status_code == 409
    assert "Device Key" in r.json()["detail"]


def test_hods_build_packs_only_for_their_own_devices(central_pc, hod, okafor):
    device = register_device(central_pc, hod, okafor)
    r = central_pc.post(
        f"/api/capture-devices/{device['id']}/capture-packs", headers=hod_of(central_pc, "EE")
    )
    assert r.status_code == 404


# --- The key at rest on a real laptop -----------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_the_app_on_windows_keeps_device_keys_under_dpapi(tmp_path):
    from nkfi_attendance.app import create_app
    from nkfi_attendance.devices.keystore import WindowsKeyStore

    app = create_app(data_dir=tmp_path, durable_writes=False)
    assert isinstance(app.state.key_store, WindowsKeyStore)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_windows_protects_the_device_key_at_rest():
    from nkfi_attendance.devices.keystore import WindowsKeyStore

    store = WindowsKeyStore()
    protected = store.protect(b"a device key")

    assert b"a device key" not in protected
    assert store.unprotect(protected) == b"a device key"
