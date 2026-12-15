"""Ticket #5: first-run setup, HOD PINs and Department scoping, through the HTTP API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import login

DEPARTMENTS = {
    "CS": "Computer Science",
    "EE": "Electrical/Electronic",
    "WF": "Welding/Fabrication",
    "AUT": "Automobile",
    "GNS": "General Studies",
}


# --- First-run setup -------------------------------------------------------


def test_fresh_machine_is_not_configured(client):
    assert client.get("/api/setup").json() == {"configured": False, "role": None}


def test_setup_records_central_pc_role(client):
    r = client.post("/api/setup", json={"role": "central_pc"})
    assert r.status_code == 201
    assert client.get("/api/setup").json() == {"configured": True, "role": "central_pc"}


def test_setup_cannot_run_twice(central_pc):
    r = central_pc.post("/api/setup", json={"role": "central_pc"})
    assert r.status_code == 409


def test_unknown_role_is_refused(client):
    assert client.post("/api/setup", json={"role": "server"}).status_code == 422
    assert client.get("/api/setup").json()["configured"] is False


def test_role_survives_restart(tmp_path):
    from fastapi.testclient import TestClient

    from nkfi_attendance.app import create_app

    with TestClient(create_app(data_dir=tmp_path)) as c:
        c.post("/api/setup", json={"role": "central_pc"})
    with TestClient(create_app(data_dir=tmp_path)) as c:
        assert c.get("/api/setup").json() == {"configured": True, "role": "central_pc"}


def test_central_pc_operations_need_setup_first(client):
    assert client.get("/api/departments").status_code == 409


# --- Departments ------------------------------------------------------------


def test_central_pc_has_the_five_departments(central_pc):
    r = central_pc.get("/api/departments")
    assert r.status_code == 200
    assert {d["code"]: d["name"] for d in r.json()} == DEPARTMENTS
    assert all(d["has_pin"] is False for d in r.json())


# --- HOD PINs ---------------------------------------------------------------


def test_hod_sets_initial_pin_and_logs_in(central_pc):
    assert central_pc.put("/api/departments/CS/pin", json={"pin": "4821"}).status_code == 204
    headers = login(central_pc, "CS", "4821")
    me = central_pc.get("/api/me", headers=headers).json()
    assert me == {"department": {"code": "CS", "name": "Computer Science"}}
    has_pin = {d["code"]: d["has_pin"] for d in central_pc.get("/api/departments").json()}
    assert has_pin["CS"] is True and has_pin["EE"] is False


def test_each_department_has_its_own_pin(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "1111"})
    central_pc.put("/api/departments/EE/pin", json={"pin": "2222"})
    r = central_pc.post("/api/logins", json={"department": "EE", "pin": "1111"})
    assert r.status_code == 401
    login(central_pc, "EE", "2222")


def test_initial_pin_cannot_be_overwritten(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    r = central_pc.put("/api/departments/CS/pin", json={"pin": "0000"})
    assert r.status_code == 409
    login(central_pc, "CS", "4821")


def test_pin_must_be_four_digits(central_pc):
    for bad in ["123", "12345", "abcd", "12 4", ""]:
        r = central_pc.put("/api/departments/CS/pin", json={"pin": bad})
        assert r.status_code == 422, bad


def test_wrong_pin_is_refused(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    r = central_pc.post("/api/logins", json={"department": "CS", "pin": "4822"})
    assert r.status_code == 401


def test_login_to_department_without_pin_is_refused(central_pc):
    r = central_pc.post("/api/logins", json={"department": "CS", "pin": "0000"})
    assert r.status_code == 401


def test_unknown_department_is_404(central_pc):
    assert central_pc.put("/api/departments/XYZ/pin", json={"pin": "1234"}).status_code == 404


def test_hod_changes_pin(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    headers = login(central_pc, "CS", "4821")
    r = central_pc.post(
        "/api/departments/CS/pin/change",
        json={"current_pin": "4821", "new_pin": "9034"},
        headers=headers,
    )
    assert r.status_code == 204
    assert (
        central_pc.post("/api/logins", json={"department": "CS", "pin": "4821"}).status_code == 401
    )
    login(central_pc, "CS", "9034")


def test_pin_change_needs_current_pin(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    headers = login(central_pc, "CS", "4821")
    r = central_pc.post(
        "/api/departments/CS/pin/change",
        json={"current_pin": "0000", "new_pin": "9034"},
        headers=headers,
    )
    assert r.status_code == 401
    login(central_pc, "CS", "4821")


def test_pin_change_needs_login(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    r = central_pc.post(
        "/api/departments/CS/pin/change", json={"current_pin": "4821", "new_pin": "9034"}
    )
    assert r.status_code == 401


def test_pin_is_never_returned_or_stored_in_plain_text(central_pc, tmp_path):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    assert "4821" not in central_pc.get("/api/departments").text
    for f in tmp_path.rglob("*"):
        if f.is_file():
            assert b"4821" not in f.read_bytes(), f


def test_repeated_wrong_pins_lock_the_department_for_a_while(central_pc, clock):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    for _ in range(5):
        central_pc.post("/api/logins", json={"department": "CS", "pin": "0000"})
    r = central_pc.post("/api/logins", json={"department": "CS", "pin": "4821"})
    assert r.status_code == 429
    clock.advance(minutes=5)
    login(central_pc, "CS", "4821")


def test_lockout_is_per_department(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    central_pc.put("/api/departments/EE/pin", json={"pin": "2222"})
    for _ in range(5):
        central_pc.post("/api/logins", json={"department": "CS", "pin": "0000"})
    login(central_pc, "EE", "2222")


# --- Logins and Department scoping -----------------------------------------


def test_hod_sees_own_department(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    headers = login(central_pc, "CS", "4821")
    r = central_pc.get("/api/departments/CS", headers=headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Computer Science"


def test_hod_cannot_read_another_department(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    headers = login(central_pc, "CS", "4821")
    assert central_pc.get("/api/departments/EE", headers=headers).status_code == 403


def test_hod_cannot_change_another_departments_pin(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    central_pc.put("/api/departments/EE/pin", json={"pin": "2222"})
    headers = login(central_pc, "CS", "4821")
    r = central_pc.post(
        "/api/departments/EE/pin/change",
        json={"current_pin": "2222", "new_pin": "9999"},
        headers=headers,
    )
    assert r.status_code == 403
    login(central_pc, "EE", "2222")


def test_department_data_needs_login(central_pc):
    assert central_pc.get("/api/departments/CS").status_code == 401
    assert central_pc.get("/api/me").status_code == 401


def test_logout_ends_the_login(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    headers = login(central_pc, "CS", "4821")
    assert central_pc.delete("/api/logins", headers=headers).status_code == 204
    assert central_pc.get("/api/me", headers=headers).status_code == 401


def test_login_expires_after_twelve_hours(central_pc, clock):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    headers = login(central_pc, "CS", "4821")
    clock.advance(hours=11, minutes=59)
    assert central_pc.get("/api/me", headers=headers).status_code == 200
    clock.advance(minutes=2)
    assert central_pc.get("/api/me", headers=headers).status_code == 401


def test_changing_pin_ends_other_logins(central_pc):
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    other = login(central_pc, "CS", "4821")
    mine = login(central_pc, "CS", "4821")
    central_pc.post(
        "/api/departments/CS/pin/change",
        json={"current_pin": "4821", "new_pin": "9034"},
        headers=mine,
    )
    assert central_pc.get("/api/me", headers=other).status_code == 401
    assert central_pc.get("/api/me", headers=mine).status_code == 200


# --- Test harness -----------------------------------------------------------


def test_health_reports_the_injected_face_engine(client):
    r = client.get("/api/health")
    assert r.json() == {"status": "ok", "face_engine": "fake-1"}


def test_production_pin_hashing_round_trips(tmp_path):
    from fastapi.testclient import TestClient

    from nkfi_attendance.app import create_app

    with TestClient(create_app(data_dir=tmp_path)) as c:
        c.post("/api/setup", json={"role": "central_pc"})
        c.put("/api/departments/CS/pin", json={"pin": "4821"})
        login(c, "CS", "4821")


def test_ui_shell_is_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "NKFI Attendance" in r.text


# --- Lecturer PINs (#6) ----------------------------------------------------------


def add_lecturer(client: TestClient, hod: dict[str, str]) -> int:
    r = client.post("/api/lecturers", json={"name": "Mrs Amina Bello", "pin": "5170"}, headers=hod)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def change_lecturer_pin(client: TestClient, lecturer: int, current: str, new: str):
    return client.post(
        f"/api/lecturers/{lecturer}/pin/change", json={"current_pin": current, "new_pin": new}
    )


def test_lecturer_changes_their_own_pin(central_pc, hod):
    lecturer = add_lecturer(central_pc, hod)
    assert change_lecturer_pin(central_pc, lecturer, "5170", "2468").status_code == 204
    # The old PIN no longer works; the new one does.
    assert change_lecturer_pin(central_pc, lecturer, "5170", "1357").status_code == 401
    assert change_lecturer_pin(central_pc, lecturer, "2468", "1357").status_code == 204


def test_repeated_wrong_lecturer_pins_lock_the_lecturer_for_a_while(central_pc, hod, clock):
    lecturer = add_lecturer(central_pc, hod)
    for _ in range(5):
        assert change_lecturer_pin(central_pc, lecturer, "0000", "2468").status_code == 401
    assert change_lecturer_pin(central_pc, lecturer, "5170", "2468").status_code == 429
    clock.advance(minutes=6)
    assert change_lecturer_pin(central_pc, lecturer, "5170", "2468").status_code == 204


def test_changing_an_unknown_lecturers_pin_gives_nothing_away(central_pc, hod):
    assert change_lecturer_pin(central_pc, 999, "5170", "2468").status_code == 401
