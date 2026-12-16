"""A Department's Timetable (#28): the weekly Lecture Slots of the Courses a Semester runs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from nkfi_attendance.timetable.service import DAYS
from tests.api.test_class_sessions import opened, turn_and_scan
from tests.api.test_devices import (
    CURRENT_SEMESTER,
    NEXT_SEMESTER,
    add_lecturer,
    build_pack,
    load_pack,
    post,
)
from tests.api.test_session_files import close, imported, session_file
from tests.conftest import hod_of, login


@pytest.fixture
def semester(central_pc, hod) -> dict[str, int]:
    """This Semester runs COM 111 and COM 112, both taught by Dr Okafor, and COM 113 with
    no Lecturer yet."""
    okafor = add_lecturer(central_pc, hod, "Dr Chinedu Okafor")
    semester = post(central_pc, "/api/semesters", CURRENT_SEMESTER, hod)["id"]
    ids = {"semester": semester, "okafor": okafor}
    for code, lecturer in (("COM 111", okafor), ("COM 112", okafor), ("COM 113", None)):
        course = post(
            central_pc, "/api/courses", {"code": code, "title": code, "level": "ND I"}, hod
        )
        base = f"/api/semesters/{semester}/courses/{course['id']}"
        assert central_pc.put(base, headers=hod).status_code == 204
        if lecturer:
            r = central_pc.put(f"{base}/lecturer", json={"lecturer_id": lecturer}, headers=hod)
            assert r.status_code == 204
        ids[code] = course["id"]
    return ids


def add_slot(client, hod, semester: dict, course: str, day: str, starts: str, ends: str):
    return client.post(
        f"/api/semesters/{semester['semester']}/courses/{semester[course]}/lecture-slots",
        json={"day": day, "starts_at": starts, "ends_at": ends},
        headers=hod,
    )


def timetable(client, hod, semester: dict) -> list[tuple[str, str, str, str]]:
    r = client.get(f"/api/semesters/{semester['semester']}/timetable", headers=hod)
    assert r.status_code == 200, r.text
    return [
        (s["course"]["code"], s["day"], s["starts_at"], s["ends_at"])
        for s in r.json()["lecture_slots"]
    ]


def test_hod_enters_a_courses_weekly_lecture_slots(central_pc, hod, semester):
    first = add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00")
    add_slot(central_pc, hod, semester, "COM 111", "thursday", "13:00", "14:00")

    assert first.status_code == 201, first.text
    assert first.json() == {
        "id": first.json()["id"],
        "course": {"id": semester["COM 111"], "code": "COM 111", "title": "COM 111"},
        "lecturer": {"id": semester["okafor"], "name": "Dr Chinedu Okafor"},
        "day": "monday",
        "starts_at": "08:00",
        "ends_at": "10:00",
    }
    assert timetable(central_pc, hod, semester) == [
        ("COM 111", "monday", "08:00", "10:00"),
        ("COM 111", "thursday", "13:00", "14:00"),
    ]


def test_the_timetable_lists_the_week_in_order(central_pc, hod, semester):
    add_slot(central_pc, hod, semester, "COM 113", "friday", "10:00", "12:00")
    add_slot(central_pc, hod, semester, "COM 112", "monday", "12:00", "14:00")
    add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00")

    assert [(code, day, start) for code, day, start, _ in timetable(central_pc, hod, semester)] == [
        ("COM 111", "monday", "08:00"),
        ("COM 112", "monday", "12:00"),
        ("COM 113", "friday", "10:00"),
    ]


def test_hod_moves_a_lecture_slot_and_removes_another(central_pc, hod, semester):
    moved = add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00").json()
    gone = add_slot(central_pc, hod, semester, "COM 112", "tuesday", "08:00", "10:00").json()
    base = f"/api/semesters/{semester['semester']}/lecture-slots"

    r = central_pc.put(
        f"{base}/{moved['id']}",
        json={"day": "wednesday", "starts_at": "10:00", "ends_at": "12:00"},
        headers=hod,
    )
    removed = central_pc.delete(f"{base}/{gone['id']}", headers=hod)

    assert r.status_code == 200, r.text
    assert removed.status_code == 204
    assert timetable(central_pc, hod, semester) == [("COM 111", "wednesday", "10:00", "12:00")]


def test_two_slots_of_one_course_cannot_overlap(central_pc, hod, semester):
    add_slot(central_pc, hod, semester, "COM 113", "monday", "08:00", "10:00")

    r = add_slot(central_pc, hod, semester, "COM 113", "monday", "09:00", "11:00")

    assert r.status_code == 409
    assert r.json()["detail"] == "COM 113 already has a Lecture Slot on Monday from 08:00 to 10:00."


def test_a_lecturer_cannot_be_timetabled_in_two_places_at_once(central_pc, hod, semester):
    add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00")

    r = add_slot(central_pc, hod, semester, "COM 112", "monday", "09:00", "10:00")

    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Dr Chinedu Okafor already teaches COM 111 on Monday from 08:00 to 10:00."
    )


def test_assigning_a_lecturer_who_is_teaching_at_that_time_is_refused(central_pc, hod, semester):
    add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00")
    add_slot(central_pc, hod, semester, "COM 113", "monday", "09:00", "11:00")
    path = f"/api/semesters/{semester['semester']}/courses/{semester['COM 113']}/lecturer"

    r = central_pc.put(path, json={"lecturer_id": semester["okafor"]}, headers=hod)

    assert r.status_code == 409
    assert r.json()["detail"] == (
        "Dr Chinedu Okafor already teaches COM 111 on Monday from 08:00 to 10:00, when COM 113"
        " has a Lecture Slot. Move one of the two Lecture Slots first."
    )


def test_a_lecturer_free_at_every_slot_is_assigned(central_pc, hod, semester):
    add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00")
    add_slot(central_pc, hod, semester, "COM 113", "monday", "10:00", "12:00")
    path = f"/api/semesters/{semester['semester']}/courses/{semester['COM 113']}/lecturer"

    r = central_pc.put(path, json={"lecturer_id": semester["okafor"]}, headers=hod)

    assert r.status_code == 204, r.text


def test_back_to_back_lectures_do_not_clash(central_pc, hod, semester):
    add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00")

    assert (
        add_slot(central_pc, hod, semester, "COM 112", "monday", "10:00", "12:00").status_code
        == 201
    )


def test_a_lecturer_may_teach_at_the_same_hour_in_a_semester_that_does_not_overlap(
    central_pc, hod, semester
):
    add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00")
    later = post(central_pc, "/api/semesters", NEXT_SEMESTER, hod)["id"]
    base = f"/api/semesters/{later}/courses/{semester['COM 112']}"
    central_pc.put(base, headers=hod)
    central_pc.put(f"{base}/lecturer", json={"lecturer_id": semester["okafor"]}, headers=hod)

    r = central_pc.post(
        f"{base}/lecture-slots",
        json={"day": "monday", "starts_at": "08:00", "ends_at": "10:00"},
        headers=hod,
    )

    assert r.status_code == 201, r.text


def test_moving_a_slot_onto_itself_is_not_a_clash(central_pc, hod, semester):
    slot = add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00").json()

    r = central_pc.put(
        f"/api/semesters/{semester['semester']}/lecture-slots/{slot['id']}",
        json={"day": "monday", "starts_at": "08:00", "ends_at": "11:00"},
        headers=hod,
    )

    assert r.status_code == 200, r.text


@pytest.mark.parametrize(
    ("day", "starts", "ends"),
    [
        ("monday", "10:00", "08:00"),  # ends before it starts
        ("monday", "08:00", "08:00"),
        ("sunday", "08:00", "10:00"),
        ("monday", "8am", "10:00"),
        ("monday", "24:00", "25:00"),
    ],
)
def test_a_slot_needs_a_weekday_and_a_start_before_its_end(
    central_pc, hod, semester, day, starts, ends
):
    assert add_slot(central_pc, hod, semester, "COM 111", day, starts, ends).status_code == 422


def test_a_slot_needs_a_course_the_semester_runs(central_pc, hod, semester):
    other = post(
        central_pc, "/api/courses", {"code": "COM 114", "title": "x", "level": "ND I"}, hod
    )
    r = central_pc.post(
        f"/api/semesters/{semester['semester']}/courses/{other['id']}/lecture-slots",
        json={"day": "monday", "starts_at": "08:00", "ends_at": "10:00"},
        headers=hod,
    )

    assert r.status_code == 404


def test_another_departments_timetable_is_not_found(central_pc, hod, semester):
    slot = add_slot(central_pc, hod, semester, "COM 111", "monday", "08:00", "10:00").json()
    welding = hod_of(central_pc, "WF")
    base = f"/api/semesters/{semester['semester']}"

    assert central_pc.get(f"{base}/timetable", headers=welding).status_code == 404
    assert (
        add_slot(central_pc, welding, semester, "COM 111", "friday", "08:00", "10:00").status_code
        == 404
    )
    assert (
        central_pc.delete(f"{base}/lecture-slots/{slot['id']}", headers=welding).status_code == 404
    )
    assert len(timetable(central_pc, hod, semester)) == 1


# --- On the Lecturer's laptop -------------------------------------------------------------


def wall_clock(moment: datetime) -> tuple[str, str]:
    """A moment as the laptop's own clock shows it: the day and HH:MM."""
    local = moment.astimezone()
    if local.weekday() == 6:
        pytest.skip("Lecture Slots run Monday to Saturday")
    return DAYS[local.weekday()], local.strftime("%H:%M")


def timetable_com111(central_pc, hod, capture_device, lecture, day, starts_at, ends_at) -> None:
    """Give COM 111 a Lecture Slot on the Central PC and load the next Capture Pack."""
    r = central_pc.post(
        f"/api/semesters/{lecture['semester']}/courses/{lecture['com111']}/lecture-slots",
        json={"day": day, "starts_at": starts_at, "ends_at": ends_at},
        headers=hod,
    )
    assert r.status_code == 201, r.text
    pack = build_pack(central_pc, hod, lecture["laptop"])
    assert load_pack(capture_device, pack).status_code == 200


def around_now(clock, before: int = 30, after: int = 60) -> tuple[str, str, str]:
    """A Lecture Slot from `before` minutes ago to `after` minutes from now."""
    day, starts_at = wall_clock(clock.now() - timedelta(minutes=before))
    end_day, ends_at = wall_clock(clock.now() + timedelta(minutes=after))
    if end_day != day:
        pytest.skip("The slot would cross midnight")
    return day, starts_at, ends_at


def com111(capture_device) -> dict:
    [course] = capture_device.get("/api/device/courses").json()
    return course


def test_the_capture_pack_carries_the_lecturers_lecture_slots(
    central_pc, hod, capture_device, lecture
):
    timetable_com111(central_pc, hod, capture_device, lecture, "monday", "08:00", "10:00")
    timetable_com111(central_pc, hod, capture_device, lecture, "thursday", "13:00", "14:00")

    assert com111(capture_device)["lecture_slots"] == [
        {"day": "monday", "starts_at": "08:00", "ends_at": "10:00"},
        {"day": "thursday", "starts_at": "13:00", "ends_at": "14:00"},
    ]


def test_the_laptop_knows_which_course_is_timetabled_now(
    central_pc, hod, capture_device, lecture, clock
):
    assert com111(capture_device)["timetabled_now"] is False
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock))

    assert com111(capture_device)["timetabled_now"] is True


def test_a_class_session_in_its_lecture_slot_is_on_the_timetable(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock))

    assert opened(capture_device, lecture)["outside_timetable"] is False


def test_opening_a_few_minutes_early_counts_as_the_lecture(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -10, 60))

    assert com111(capture_device)["timetabled_now"] is True
    assert opened(capture_device, lecture)["outside_timetable"] is False


def test_a_make_up_lecture_outside_every_slot_is_allowed_and_marked(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -120, 180))

    session = opened(capture_device, lecture)

    assert session["outside_timetable"] is True
    open_now = capture_device.get("/api/class-sessions/open").json()
    assert open_now["outside_timetable"] is True  # still marked after the laptop reloads it


def test_a_course_with_no_lecture_slots_is_never_outside_the_timetable(capture_device, lecture):
    """Until the HOD enters the Timetable there is nothing to be outside of."""
    assert opened(capture_device, lecture)["outside_timetable"] is False


# --- On the Central PC, once the Session File is imported ---------------------------------


def test_a_make_up_lecture_stays_marked_outside_the_timetable_after_import(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -120, 180))
    session = opened(capture_device, lecture)
    clock.advance(minutes=90)
    close(capture_device, session)

    held = imported(central_pc, hod, session_file(capture_device, session))["class_session"]

    assert held["outside_timetable"] is True
    [line] = central_pc.get(
        f"/api/semesters/{lecture['semester']}/held-class-sessions", headers=hod
    ).json()
    assert line["outside_timetable"] is True
    again = central_pc.get(f"/api/held-class-sessions/{held['id']}", headers=hod).json()
    assert again["outside_timetable"] is True


def missed_lectures(central_pc, hod, semester: int) -> list[dict]:
    r = central_pc.get(f"/api/semesters/{semester}/missed-lectures", headers=hod)
    assert r.status_code == 200, r.text
    return r.json()


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


def test_a_past_lecture_slot_with_no_class_session_is_a_missed_lecture(
    central_pc, hod, capture_device, lecture, clock
):
    """COM 111 is timetabled from an hour from now, for an hour, and nobody opens it."""
    start = clock.now() + timedelta(hours=1)
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    assert missed_lectures(central_pc, hod, lecture["semester"]) == []  # not over yet

    clock.advance(hours=3)

    assert missed_lectures(central_pc, hod, lecture["semester"]) == [
        {
            "lecturer": {"id": lecture["okafor"], "name": "Dr Chinedu Okafor"},
            "course": {"id": lecture["com111"], "code": "COM 111", "title": "COM 111"},
            "starts_at": iso(start),
            "ends_at": iso(start + timedelta(hours=1)),
        }
    ]


def test_a_lecture_is_missed_until_its_session_file_is_imported(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    clock.advance(minutes=50)  # ten minutes early: still this lecture
    session = opened(capture_device, lecture)
    clock.advance(minutes=70)
    close(capture_device, session)
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1

    imported(central_pc, hod, session_file(capture_device, session))

    assert missed_lectures(central_pc, hod, lecture["semester"]) == []


def test_a_lecture_slot_counts_only_from_when_it_was_timetabled(
    central_pc, hod, capture_device, lecture, clock
):
    """Entered mid-lecture: this week's lecture had already begun, and the weeks before
    weren't on the Timetable, so neither is missed. Next week's is."""
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, 30, 60))
    clock.advance(hours=2)
    assert missed_lectures(central_pc, hod, lecture["semester"]) == []

    clock.advance(days=7)
    hod = login(central_pc, "CS", "4821")

    [missed] = missed_lectures(central_pc, hod, lecture["semester"])
    assert missed["starts_at"] == iso(clock.now() - timedelta(hours=2, minutes=30))


def test_a_void_class_session_does_not_hold_the_lecture(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    clock.advance(minutes=60)
    session = opened(capture_device, lecture)
    clock.advance(minutes=60)
    close(capture_device, session)
    held = imported(central_pc, hod, session_file(capture_device, session))["class_session"]

    r = central_pc.post(
        f"/api/held-class-sessions/{held['id']}/void",
        json={"reason": "Opened by mistake"},
        headers=hod,
    )

    assert r.status_code == 200, r.text
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1


def test_missed_lectures_never_change_an_attendance_rate(
    central_pc, hod, capture_device, lecture, clock
):
    """One make-up lecture with Ngozi Present, then a Lecture Slot nobody holds."""
    session = opened(capture_device, lecture)
    turn_and_scan(capture_device, session, "ngozi")
    clock.advance(minutes=30)
    close(capture_device, session)
    imported(central_pc, hod, session_file(capture_device, session))
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    clock.advance(hours=3)
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1

    r = central_pc.get(f"/api/semesters/{lecture['semester']}/attendance-summary", headers=hod)

    [com111] = r.json()["courses"]
    assert com111["class_sessions"] == 1
    ngozi = next(s for s in com111["students"] if s["student"]["id"] == lecture["ngozi"])
    assert (ngozi["class_sessions"], ngozi["attendance_rate"]) == (1, 1.0)


def test_another_departments_missed_lectures_are_not_found(central_pc, hod, lecture):
    r = central_pc.get(
        f"/api/semesters/{lecture['semester']}/missed-lectures", headers=hod_of(central_pc, "WF")
    )

    assert r.status_code == 404
