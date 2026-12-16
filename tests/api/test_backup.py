"""Backups (#17): the Central PC copies its record to a Backup Drive at the Backup Interval,
catching up the next time it runs if it was off when a backup fell due, and restores onto a
fresh Central PC with the Recovery Key."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import login
from tests.fakes import FakeClock, FakeOffsite


@pytest.fixture
def drive(tmp_path: Path) -> Path:
    """The folder on the USB drive that backups go to."""
    folder = tmp_path / "usb" / "NKFI backups"
    folder.mkdir(parents=True)
    return folder


def check(client: TestClient) -> None:
    """What the backup timer does every few minutes while the app runs, and at start-up."""
    client.app.state.backup_timer.check()  # type: ignore[attr-defined]


def set_up_backups(client: TestClient, hod, drive: Path, interval: str = "daily") -> None:
    r = client.put(
        "/api/backup/settings", json={"folder": str(drive), "interval": interval}, headers=hod
    )
    assert r.status_code == 204, r.text


def backups_on(drive: Path) -> list[str]:
    return sorted(p.name for p in drive.glob("*.nkfibackup"))


def test_a_backup_is_written_to_the_backup_drive_when_one_is_due(central_pc, hod, drive):
    set_up_backups(central_pc, hod, drive)

    check(central_pc)

    [name] = backups_on(drive)
    assert name.startswith("nkfi-backup-2027-01-11-")  # the date on the Central PC's clock


def test_the_first_backup_is_made_as_soon_as_backups_are_set_up(central_pc, hod, drive):
    set_up_backups(central_pc, hod, drive, "monthly")

    assert len(backups_on(drive)) == 1


def test_a_weekly_backup_is_made_again_only_once_the_week_is_up(
    central_pc, hod, drive, clock: FakeClock
):
    set_up_backups(central_pc, hod, drive, "weekly")
    check(central_pc)

    clock.advance(days=6)
    check(central_pc)
    assert len(backups_on(drive)) == 1

    clock.advance(days=1)
    check(central_pc)
    assert len(backups_on(drive)) == 2


def status(client: TestClient) -> dict:
    """The status, logging the HOD in again: a login ends after 12 hours, and these tests
    move the clock on by days."""
    r = client.get("/api/backup", headers=login(client, "CS", "4821"))
    assert r.status_code == 200, r.text
    return r.json()


def test_a_backup_missed_while_the_pc_was_off_is_made_as_soon_as_it_is_back_on(
    central_pc, hod, drive, clock: FakeClock
):
    set_up_backups(central_pc, hod, drive, "daily")
    check(central_pc)

    clock.advance(days=4)  # a power cut over a long weekend: no checks ran
    check(central_pc)
    check(central_pc)

    assert len(backups_on(drive)) == 2  # one catch-up backup, not one per missed day
    assert status(central_pc)["warnings"] == []


@pytest.mark.parametrize(("interval", "days"), [("daily", 1), ("fortnightly", 14), ("monthly", 30)])
def test_each_backup_interval_waits_its_number_of_days(
    central_pc, hod, drive, clock: FakeClock, interval, days
):
    set_up_backups(central_pc, hod, drive, interval)
    check(central_pc)
    clock.advance(days=days - 1)
    check(central_pc)
    assert len(backups_on(drive)) == 1
    clock.advance(days=1)
    check(central_pc)
    assert len(backups_on(drive)) == 2


def test_the_status_says_when_the_next_backup_is_due(central_pc, hod, drive):
    set_up_backups(central_pc, hod, drive, "weekly")
    check(central_pc)

    s = status(central_pc)

    assert s["settings"] == {"folder": str(drive), "interval": "weekly"}
    assert s["drive_present"] is True
    assert s["last_backup"]["made_at"] == "2027-01-11T08:00:00+00:00"
    assert s["next_due_on"] == "2027-01-18"
    assert s["warnings"] == []


def test_the_hod_is_warned_while_backups_are_not_set_up(central_pc, hod):
    assert status(central_pc)["warnings"] == ["not_set_up"]


def test_the_hod_is_warned_when_the_backup_drive_is_unplugged(central_pc, hod, drive, clock):
    set_up_backups(central_pc, hod, drive, "weekly")
    check(central_pc)
    drive.rename(drive.with_name("elsewhere"))  # the USB drive taken away

    clock.advance(days=7)
    check(central_pc)

    s = status(central_pc)
    assert s["drive_present"] is False
    assert s["warnings"] == ["drive_missing"]
    assert s["last_failure"]["problem"] == "drive_missing"


def test_the_hod_is_warned_when_the_last_backup_is_too_old(central_pc, hod, drive, clock):
    set_up_backups(central_pc, hod, drive, "weekly")
    check(central_pc)
    drive.rename(drive.with_name("elsewhere"))

    clock.advance(days=7)
    assert status(central_pc)["warnings"] == ["drive_missing"]  # due today: not late yet
    clock.advance(days=1)
    assert status(central_pc)["warnings"] == ["drive_missing", "overdue"]


def test_backups_go_on_after_the_pcs_clock_is_set_back(central_pc, hod, drive, clock):
    """A flat CMOS battery resets the date; the last backup then looks to be in the future."""
    set_up_backups(central_pc, hod, drive, "weekly")
    clock.advance(days=-400)

    check(central_pc)

    kept = backups_on(drive)
    assert len(kept) == 2
    assert any(name.startswith("nkfi-backup-2025-12-") for name in kept)


def test_a_backup_made_under_a_clock_set_back_is_kept(central_pc, hod, drive, clock):
    set_up_backups(central_pc, hod, drive, "daily")
    for _ in range(5):
        clock.advance(days=1)
        check(central_pc)
    clock.advance(days=-400)

    r = central_pc.post("/api/backups", headers=login(central_pc, "CS", "4821"))

    assert r.json()["file_name"] in backups_on(drive)
    assert len(backups_on(drive)) == 5


def test_backing_up_now_makes_a_backup_even_when_none_is_due(central_pc, hod, drive, clock):
    set_up_backups(central_pc, hod, drive, "monthly")
    check(central_pc)
    clock.advance(minutes=5)

    r = central_pc.post("/api/backups", headers=hod)

    assert r.status_code == 201, r.text
    assert r.json()["file_name"] in backups_on(drive)
    assert len(backups_on(drive)) == 2


def test_backing_up_now_without_the_drive_says_to_plug_it_in(central_pc, hod, drive):
    set_up_backups(central_pc, hod, drive)
    drive.rename(drive.with_name("elsewhere"))

    r = central_pc.post("/api/backups", headers=hod)

    assert r.status_code == 409
    assert "Plug in the USB drive" in r.json()["detail"]


def test_the_backup_folder_must_exist_when_it_is_chosen(central_pc, hod, tmp_path):
    r = central_pc.put(
        "/api/backup/settings",
        json={"folder": str(tmp_path / "no-such-drive"), "interval": "daily"},
        headers=hod,
    )
    assert r.status_code == 422
    assert "Plug in the USB drive" in r.json()["detail"]


def test_only_the_newest_backups_are_kept_on_the_drive(central_pc, hod, drive, clock):
    set_up_backups(central_pc, hod, drive, "daily")
    for _ in range(7):
        check(central_pc)
        clock.advance(days=1)

    kept = backups_on(drive)
    assert len(kept) == 5
    assert kept[0].startswith("nkfi-backup-2027-01-13-")  # the two oldest are gone


def test_backups_are_set_up_only_by_a_logged_in_hod(central_pc, drive):
    r = central_pc.put("/api/backup/settings", json={"folder": str(drive), "interval": "daily"})
    assert r.status_code == 401
    assert central_pc.get("/api/backup/recovery-key").status_code == 401


def test_a_capture_device_makes_no_backups(capture_device):
    assert capture_device.get("/api/backup").status_code == 409
    check(capture_device)  # nothing set up there, and nothing happens


# --- What a backup holds, and restoring it ----------------------------------------------


@pytest.fixture
def records(central_pc, hod, face_engine) -> dict[str, int]:
    """A Department's records with face data in them: a Lecturer, a Semester, an enrolled
    Student on a Course."""
    from tests.api.conftest import NGOZI, enroll
    from tests.api.test_corrections import enter_paper
    from tests.api.test_devices import (
        CURRENT_SEMESTER,
        add_lecturer,
        add_student,
        post,
        register_device,
        run_course,
    )

    okafor = add_lecturer(central_pc, hod, "Dr Chinedu Okafor")
    semester = post(central_pc, "/api/semesters", CURRENT_SEMESTER, hod)["id"]
    ngozi = add_student(central_pc, hod, "ND/CS/24/001", "Ngozi Eze")
    com111 = run_course(central_pc, hod, semester, "COM 111", okafor, [ngozi])
    enroll(central_pc, hod, face_engine, ngozi, "ngozi", NGOZI)
    register_device(central_pc, hod, okafor)
    lecture = {"semester": semester, "com111": com111}
    held_on_paper = enter_paper(
        central_pc,
        hod,
        lecture,
        [ngozi],
        opened_at="2027-01-08T08:00:00+01:00",
        closed_at="2027-01-08T10:00:00+01:00",
    )
    assert held_on_paper.status_code == 201, held_on_paper.text
    sheet = central_pc.get(f"/api/semesters/{semester}/attendance-summary/sheet.xlsx", headers=hod)
    assert sheet.status_code == 200, sheet.text
    return {
        "semester": semester,
        "ngozi": ngozi,
        "code": sheet.headers["X-Verification-Code"],
    }


def made_backup(central_pc, hod, drive) -> bytes:
    set_up_backups(central_pc, hod, drive)
    check(central_pc)
    [name] = backups_on(drive)
    return (drive / name).read_bytes()


def recovery_key(client: TestClient, hod) -> str:
    r = client.get("/api/backup/recovery-key", headers=hod)
    assert r.status_code == 200, r.text
    return r.json()["recovery_key"]


def test_a_backup_holds_no_readable_names_or_face_data(central_pc, hod, drive, records):
    content = made_backup(central_pc, hod, drive)

    assert b"Ngozi Eze" not in content
    assert b"ND/CS/24/001" not in content
    assert b"ngozi-1" not in content  # the Enrollment Photo's bytes


def test_the_recovery_key_is_six_groups_of_four(central_pc, hod):
    key = recovery_key(central_pc, hod)
    groups = key.split("-")
    assert [len(g) for g in groups] == [4] * 6
    assert recovery_key(central_pc, hod) == key  # the same key every time


@pytest.fixture
def replacement(tmp_path, clock, face_engine):
    """A fresh Central PC bought after the old one died: the app installed, nothing set up."""
    from tests.conftest import machine

    with machine(tmp_path / "replacement", clock, face_engine) as c:
        yield c


def restore(client: TestClient, content: bytes, key: str):
    return client.post(
        "/api/restore",
        content=content,
        headers={"Content-Type": "application/octet-stream", "X-Recovery-Key": key},
    )


def test_a_backup_restores_onto_a_fresh_central_pc_with_every_record(
    central_pc, hod, drive, records, replacement
):
    content = made_backup(central_pc, hod, drive)
    key = recovery_key(central_pc, hod)
    before = {
        path: central_pc.get(path, headers=hod).json()
        for path in (
            "/api/students",
            "/api/lecturers",
            "/api/semesters",
            f"/api/semesters/{records['semester']}/courses",
            f"/api/students/{records['ngozi']}/face-enrollment",
            f"/api/semesters/{records['semester']}/attendance-summary",
            "/api/capture-devices",
            f"/api/attendance-sheets/{records['code']}",
        )
    }

    r = restore(replacement, content, key)

    assert r.status_code == 201, r.text
    assert replacement.get("/api/setup").json() == {"configured": True, "role": "central_pc"}
    restored_hod = login(replacement, "CS", "4821")  # the same HOD PIN as before
    for path, body in before.items():
        assert replacement.get(path, headers=restored_hod).json() == body, path
    assert recovery_key(replacement, restored_hod) == key  # later backups open with it too


def test_the_recovery_key_may_be_typed_in_lower_case_without_dashes(
    central_pc, hod, drive, replacement
):
    content = made_backup(central_pc, hod, drive)
    typed = recovery_key(central_pc, hod).replace("-", " ").lower()

    assert restore(replacement, content, typed).status_code == 201


def test_a_wrong_recovery_key_restores_nothing(central_pc, hod, drive, replacement):
    content = made_backup(central_pc, hod, drive)

    r = restore(replacement, content, "AAAA-AAAA-AAAA-AAAA-AAAA-AAAA")

    assert r.status_code == 422
    assert "Recovery Key doesn't open this backup" in r.json()["detail"]
    assert replacement.get("/api/setup").json()["configured"] is False


def test_a_file_that_is_not_a_backup_is_refused(replacement):
    r = restore(replacement, b"PK\x03\x04 a spreadsheet", "AAAA")
    assert r.status_code == 422
    assert "isn't an NKFI Attendance backup" in r.json()["detail"]


def test_a_backup_is_not_restored_over_a_machine_already_set_up(central_pc, hod, drive):
    content = made_backup(central_pc, hod, drive)

    r = restore(central_pc, content, recovery_key(central_pc, hod))

    assert r.status_code == 409


# --- The optional Off-site Copy (Supabase, faked) --------------------------------------

SUPABASE = {"url": "https://nkfi.supabase.co", "bucket": "backups", "key": "service-key-xyz"}


def set_up_offsite(client: TestClient, hod) -> None:
    assert client.put("/api/backup/offsite", json=SUPABASE, headers=hod).status_code == 204


def test_the_offsite_copy_is_the_encrypted_backup_and_nothing_more(
    central_pc, hod, drive, records, offsite
):
    set_up_offsite(central_pc, hod)

    content = made_backup(central_pc, hod, drive)

    assert offsite.uploads == {"nkfi-attendance-latest.nkfibackup": content}
    assert b"ngozi-1" not in content
    assert status(central_pc)["last_backup"]["offsite"] == "copied"


def test_without_internet_the_backup_drive_still_gets_its_backup(central_pc, hod, drive, offsite):
    set_up_offsite(central_pc, hod)
    offsite.offline = True

    made_backup(central_pc, hod, drive)

    s = status(central_pc)
    assert s["last_backup"]["offsite"] == "failed"
    assert s["warnings"] == ["offsite_failed"]


def test_an_offsite_copy_that_breaks_never_costs_the_usb_backup(
    central_pc, hod, drive, offsite, clock
):
    set_up_offsite(central_pc, hod)
    offsite.broken = True  # an error nobody foresaw, such as a mistyped address

    made_backup(central_pc, hod, drive)
    clock.advance(minutes=5)
    check(central_pc)  # the next check finds the backup made, so makes no other

    assert len(backups_on(drive)) == 1
    assert status(central_pc)["warnings"] == ["offsite_failed"]


def test_a_failed_offsite_copy_is_still_warned_about_while_the_drive_is_missing(
    central_pc, hod, drive, offsite, clock
):
    set_up_offsite(central_pc, hod)
    offsite.offline = True
    made_backup(central_pc, hod, drive)
    drive.rename(drive.with_name("elsewhere"))
    clock.advance(days=1)
    check(central_pc)

    assert status(central_pc)["warnings"] == ["drive_missing", "offsite_failed"]


def test_with_no_offsite_copy_set_up_nothing_leaves_the_pc(central_pc, hod, drive, offsite):
    made_backup(central_pc, hod, drive)

    assert offsite.uploads == {}
    assert status(central_pc)["last_backup"]["offsite"] is None


def test_the_supabase_key_is_never_shown_again(central_pc, hod):
    set_up_offsite(central_pc, hod)

    s = central_pc.get("/api/backup", headers=hod)

    assert s.json()["offsite"] == {"url": SUPABASE["url"], "bucket": SUPABASE["bucket"]}
    assert SUPABASE["key"] not in s.text


def test_the_offsite_copy_can_be_turned_off(central_pc, hod, drive, offsite):
    set_up_offsite(central_pc, hod)
    assert central_pc.delete("/api/backup/offsite", headers=hod).status_code == 204

    made_backup(central_pc, hod, drive)

    assert offsite.uploads == {}


def test_the_supabase_address_must_be_https(central_pc, hod):
    r = central_pc.put(
        "/api/backup/offsite", json=SUPABASE | {"url": "http://nkfi.supabase.co"}, headers=hod
    )
    assert r.status_code == 422


def test_a_backup_due_when_the_app_starts_is_made_straight_away(tmp_path, clock, drive):
    """The one test of the timer's own thread: after a power cut, starting the app is enough."""
    from nkfi_attendance.app import create_app
    from tests.conftest import TEST_SCRYPT_COST

    def app():
        return create_app(
            data_dir=tmp_path / "pc",
            clock=clock,
            scrypt_cost=TEST_SCRYPT_COST,
            durable_writes=False,
            backup_check_seconds=3600,
            offsite=FakeOffsite(),
        )

    with TestClient(app()) as pc:
        assert pc.post("/api/setup", json={"role": "central_pc"}).status_code == 201
        pc.put("/api/departments/CS/pin", json={"pin": "4821"})
        set_up_backups(pc, login(pc, "CS", "4821"), drive, "weekly")
    made = len(backups_on(drive))  # the first start may have made one already: due at once

    clock.advance(days=9)  # the PC was off when the next one fell due
    with TestClient(app()):
        deadline = time.monotonic() + 10
        while len(backups_on(drive)) == made and time.monotonic() < deadline:
            time.sleep(0.05)

    assert len(backups_on(drive)) == made + 1
