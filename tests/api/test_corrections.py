"""Corrections, Void Class Sessions and Paper Class Sessions (#14): how an HOD fixes the
master record on the Central PC after the Session Files are in."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.api.test_class_sessions import opened, turn_and_scan
from tests.api.test_reports import course_in, hold, row_of, summary
from tests.api.test_session_files import close, imported, session_file
from tests.api.test_timetable import around_now, timetable_com111
from tests.conftest import hod_of


def held(central_pc: TestClient, hod: dict[str, str], session_id: int) -> dict:
    r = central_pc.get(f"/api/held-class-sessions/{session_id}", headers=hod)
    assert r.status_code == 200, r.text
    return r.json()


def correct(
    central_pc: TestClient,
    hod: dict[str, str],
    session_id: int,
    student: int,
    status: str,
    reason: str = "Left after the first ten minutes",
):
    return central_pc.post(
        f"/api/held-class-sessions/{session_id}/corrections",
        json={"student_id": student, "status": status, "reason": reason},
        headers=hod,
    )


def void(
    central_pc: TestClient, hod: dict[str, str], session_id: int, reason: str = "Opened twice"
):
    return central_pc.post(
        f"/api/held-class-sessions/{session_id}/void", json={"reason": reason}, headers=hod
    )


def mark_of(session: dict, student: int) -> dict:
    return next(m for m in session["marks"] if m["student"]["id"] == student)


# --- Corrections ------------------------------------------------------------------------------


def test_hod_corrects_an_attendance_mark_with_a_reason(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    clock.advance(hours=1)

    r = correct(central_pc, hod, session["id"], lecture["ibrahim"], "present", "Signed in late")

    assert r.status_code == 201, r.text
    assert r.json() == {
        "id": r.json()["id"],
        "student": {
            "id": lecture["ibrahim"],
            "matric_number": "ND/CS/24/002",
            "name": "Ibrahim Sani",
        },
        "status_before": "absent",
        "status": "present",
        "reason": "Signed in late",
        "corrected_at": "2027-01-11T10:30:00+00:00",
    }
    after = held(central_pc, hod, session["id"])
    assert mark_of(after, lecture["ibrahim"])["status"] == "present"
    assert after["present"] == 2


def test_a_correction_needs_a_reason(central_pc, hod, capture_device, lecture, clock):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))

    for reason in ("", "   "):
        r = correct(central_pc, hod, session["id"], lecture["ibrahim"], "present", reason)
        assert r.status_code == 422, r.text

    assert held(central_pc, hod, session["id"])["corrections"] == []


def test_corrections_are_kept_in_an_append_only_history(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    correct(central_pc, hod, session["id"], lecture["ngozi"], "absent", "Left early")
    clock.advance(minutes=5)
    correct(central_pc, hod, session["id"], lecture["ngozi"], "present", "Came back")

    history = held(central_pc, hod, session["id"])["corrections"]

    assert [(c["status_before"], c["status"], c["reason"]) for c in history] == [
        ("present", "absent", "Left early"),
        ("absent", "present", "Came back"),
    ]
    first = history[0]["id"]
    path = f"/api/held-class-sessions/{session['id']}/corrections/{first}"
    assert central_pc.delete(path, headers=hod).status_code in (404, 405)
    assert central_pc.put(path, json={"reason": "x"}, headers=hod).status_code in (404, 405)


def test_the_database_refuses_to_change_or_remove_a_correction(
    central_pc, hod, capture_device, lecture, clock
):
    import sqlite3

    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    correct(central_pc, hod, session["id"], lecture["ngozi"], "absent")
    db = central_pc.app.state.db  # type: ignore[attr-defined]

    with pytest.raises(sqlite3.IntegrityError), db.connect() as conn:
        conn.execute("UPDATE corrections SET reason = 'nothing happened'")
    with pytest.raises(sqlite3.IntegrityError), db.connect() as conn:
        conn.execute("DELETE FROM corrections")


def test_a_correction_to_the_status_already_held_is_refused(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))

    r = correct(central_pc, hod, session["id"], lecture["ngozi"], "present")

    assert r.status_code == 409
    assert "already Present" in r.json()["detail"]


def test_a_correction_counts_toward_the_attendance_rate(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    correct(central_pc, hod, session["id"], lecture["ngozi"], "absent")
    correct(central_pc, hod, session["id"], lecture["kemi"], "present", "Signed the register")

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert row_of(com111, lecture["ngozi"])["present"] == 0
    assert row_of(com111, lecture["kemi"])["present"] == 1


def test_a_student_without_a_mark_in_the_class_session_is_not_found(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))

    r = correct(central_pc, hod, session["id"], 9999, "present")

    assert r.status_code == 404


def test_another_departments_class_session_is_not_found(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    ee = hod_of(central_pc, "EE")

    assert (
        central_pc.get(f"/api/held-class-sessions/{session['id']}", headers=ee).status_code == 404
    )
    assert correct(central_pc, ee, session["id"], lecture["ibrahim"], "present").status_code == 404
    assert void(central_pc, ee, session["id"]).status_code == 404


# --- Void Class Sessions ------------------------------------------------------------------------


def test_a_void_class_session_counts_toward_no_students_attendance_rate(
    central_pc, hod, capture_device, lecture, clock
):
    hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi", "ibrahim"))
    clock.advance(minutes=5)
    mistake = hold(central_pc, hod, capture_device, lecture, clock)

    r = void(central_pc, hod, mistake["id"], "Opened by mistake right after the lecture")

    assert r.status_code == 200, r.text
    assert r.json()["void"] == {
        "reason": "Opened by mistake right after the lecture",
        "voided_at": "2027-01-11T11:05:00+00:00",
    }
    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")
    assert com111["class_sessions"] == 1
    rates = {s["student"]["name"]: (s["present"], s["class_sessions"]) for s in com111["students"]}
    assert rates == {"Ngozi Eze": (1, 1), "Ibrahim Sani": (1, 1), "Kemi Ajayi": (0, 1)}


def test_voiding_needs_a_reason(central_pc, hod, capture_device, lecture, clock):
    session = hold(central_pc, hod, capture_device, lecture, clock)

    assert void(central_pc, hod, session["id"], " ").status_code == 422
    assert held(central_pc, hod, session["id"])["void"] is None


def test_a_void_class_session_takes_no_corrections_and_is_not_voided_twice(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock)
    void(central_pc, hod, session["id"])

    assert correct(central_pc, hod, session["id"], lecture["ngozi"], "present").status_code == 409
    again = void(central_pc, hod, session["id"])
    assert again.status_code == 409
    assert "already void" in again.json()["detail"]


def test_importing_a_void_class_sessions_file_again_leaves_it_void(
    central_pc, hod, capture_device, lecture, clock
):
    session = opened(capture_device, lecture)
    clock.advance(minutes=90)
    close(capture_device, session)
    content = session_file(capture_device, session)
    first = imported(central_pc, hod, content)["class_session"]
    void(central_pc, hod, first["id"])

    again = central_pc.post(
        "/api/session-files",
        content=content,
        headers={**hod, "Content-Type": "application/octet-stream"},
    )

    assert again.status_code == 200
    assert held(central_pc, hod, first["id"])["void"] is not None


# --- Paper Class Sessions -----------------------------------------------------------------------


def enter_paper(
    central_pc: TestClient, hod: dict[str, str], lecture: dict[str, int], present: list[int], **body
):
    return central_pc.post(
        f"/api/semesters/{lecture['semester']}/paper-class-sessions",
        json={
            "course_id": lecture["com111"],
            "opened_at": "2027-01-11T08:00:00+01:00",
            "closed_at": "2027-01-11T10:00:00+01:00",
            "present_student_ids": present,
            "reason": "The laptop wouldn't start",
            **body,
        },
        headers=hod,
    )


def test_hod_enters_a_paper_class_session_whose_present_marks_are_all_manual_marks(
    central_pc, hod, lecture, clock
):
    clock.advance(hours=4)

    r = enter_paper(central_pc, hod, lecture, [lecture["ngozi"], lecture["kemi"]])

    assert r.status_code == 201, r.text
    session = r.json()
    assert session["paper"] is True
    assert session["capture_device"] is None
    assert session["lecturer"] == {"id": lecture["okafor"], "name": "Dr Chinedu Okafor"}
    assert session["opened_at"] == "2027-01-11T07:00:00+00:00"
    assert (session["present"], session["expected"]) == (2, 3)
    marks = {
        m["student"]["name"]: (m["status"], m["method"], m["reason"]) for m in session["marks"]
    }
    assert marks == {
        "Ngozi Eze": ("present", "manual", "The laptop wouldn't start"),
        "Kemi Ajayi": ("present", "manual", "The laptop wouldn't start"),
        "Ibrahim Sani": ("absent", None, None),
    }
    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")
    assert com111["class_sessions"] == 1
    assert row_of(com111, lecture["kemi"])["manual_marks"] == [
        {"opened_at": session["opened_at"], "reason": "The laptop wouldn't start", "paper": True}
    ]


def test_a_paper_class_session_needs_a_reason_and_its_times_in_order(
    central_pc, hod, lecture, clock
):
    clock.advance(hours=4)

    assert enter_paper(central_pc, hod, lecture, [], reason="").status_code == 422
    backwards = enter_paper(
        central_pc,
        hod,
        lecture,
        [],
        opened_at="2027-01-11T10:00:00+01:00",
        closed_at="2027-01-11T08:00:00+01:00",
    )
    assert backwards.status_code == 422
    assert "closed after it opened" in backwards.json()["detail"]


def test_a_paper_class_session_cannot_be_dated_after_now(central_pc, hod, lecture):
    r = enter_paper(
        central_pc,
        hod,
        lecture,
        [],
        opened_at="2027-01-11T10:00:00+00:00",
        closed_at="2027-01-11T11:00:00+00:00",
    )

    assert r.status_code == 422
    assert "hasn't happened yet" in r.json()["detail"]


def test_a_paper_class_session_marks_only_students_registered_on_the_course(
    central_pc, hod, lecture, clock
):
    clock.advance(hours=4)

    r = enter_paper(central_pc, hod, lecture, [9999])

    assert r.status_code == 422
    assert "registered" in r.json()["detail"]


def test_a_paper_class_session_for_a_course_the_semester_doesnt_run_is_not_found(
    central_pc, hod, lecture, clock
):
    clock.advance(hours=4)

    assert enter_paper(central_pc, hod, lecture, [], course_id=9999).status_code == 404


def test_finishing_a_class_session_on_paper_keeps_the_marks_already_scanned(
    central_pc, hod, capture_device, lecture, clock
):
    """The laptop died at 08:05, after Ngozi's scan. Revived, it closed the Class Session and
    handed it over; the rest of the lecture was taken on paper."""
    session = opened(capture_device, lecture)
    clock.advance(minutes=1)
    turn_and_scan(capture_device, session, "ngozi")
    clock.advance(minutes=89)
    close(capture_device, session)
    scanned = imported(central_pc, hod, session_file(capture_device, session))["class_session"]

    r = central_pc.post(
        f"/api/held-class-sessions/{scanned['id']}/paper",
        json={
            "present_student_ids": [lecture["ngozi"], lecture["ibrahim"]],
            "reason": "Battery died mid-lecture",
        },
        headers=hod,
    )

    assert r.status_code == 200, r.text
    finished = r.json()
    assert finished["paper"] is True
    marks = {m["student"]["name"]: (m["status"], m["method"]) for m in finished["marks"]}
    assert marks == {
        "Ngozi Eze": ("present", "matched"),
        "Ibrahim Sani": ("present", "manual"),
        "Kemi Ajayi": ("absent", None),
    }
    assert mark_of(finished, lecture["ibrahim"])["reason"] == "Battery died mid-lecture"
    again = central_pc.post(
        f"/api/held-class-sessions/{scanned['id']}/paper",
        json={"present_student_ids": [lecture["kemi"]], "reason": "Again"},
        headers=hod,
    )
    assert again.status_code == 409


# --- The summary --------------------------------------------------------------------------------


def test_the_summary_shows_corrections_voids_and_paper_class_sessions(
    central_pc, hod, capture_device, lecture, clock
):
    fixed = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    clock.advance(minutes=5)
    mistake = hold(central_pc, hod, capture_device, lecture, clock)
    correct(central_pc, hod, fixed["id"], lecture["ibrahim"], "present", "Signed in late")
    void(central_pc, hod, mistake["id"], "Opened by mistake")
    paper = enter_paper(central_pc, hod, lecture, [lecture["kemi"]]).json()

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert com111["class_sessions"] == 2
    assert com111["void_class_sessions"] == [
        {
            "id": mistake["id"],
            "opened_at": mistake["opened_at"],
            "reason": "Opened by mistake",
            "voided_at": "2027-01-11T11:05:00+00:00",
        }
    ]
    assert com111["paper_class_sessions"] == [
        {"id": paper["id"], "opened_at": paper["opened_at"], "reason": "The laptop wouldn't start"}
    ]
    assert row_of(com111, lecture["ibrahim"])["corrections"] == [
        {
            "opened_at": fixed["opened_at"],
            "status_before": "absent",
            "status": "present",
            "reason": "Signed in late",
            "corrected_at": "2027-01-11T11:05:00+00:00",
            "void": False,
        }
    ]
    assert row_of(com111, lecture["ngozi"])["corrections"] == []


def test_the_semesters_class_sessions_are_listed_for_the_hod_to_fix(
    central_pc, hod, capture_device, lecture, clock
):
    first = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    clock.advance(minutes=5)
    second = hold(central_pc, hod, capture_device, lecture, clock)
    void(central_pc, hod, second["id"])
    correct(central_pc, hod, first["id"], lecture["kemi"], "present", "Signed the register")

    r = central_pc.get(f"/api/semesters/{lecture['semester']}/held-class-sessions", headers=hod)

    assert r.status_code == 200, r.text
    listed = [
        (
            s["id"],
            s["course"]["code"],
            s["present"],
            s["expected"],
            s["corrections"],
            s["void"] is None,
        )
        for s in r.json()
    ]
    assert listed == [
        (second["id"], "COM 111", 0, 3, 0, False),
        (first["id"], "COM 111", 2, 3, 1, True),
    ]
    other = hod_of(central_pc, "EE")
    assert (
        central_pc.get(
            f"/api/semesters/{lecture['semester']}/held-class-sessions", headers=other
        ).status_code
        == 404
    )


def test_a_correction_to_present_in_a_paper_class_session_is_a_manual_mark(
    central_pc, hod, lecture, clock
):
    """With no laptop, every Present mark in it was made by hand."""
    clock.advance(hours=4)
    paper = enter_paper(central_pc, hod, lecture, [lecture["ngozi"]]).json()

    correct(central_pc, hod, paper["id"], lecture["kemi"], "present", "Her name was on page two")

    kemi = mark_of(held(central_pc, hod, paper["id"]), lecture["kemi"])
    assert (kemi["status"], kemi["method"], kemi["reason"]) == (
        "present",
        "manual",
        "Her name was on page two",
    )
    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")
    assert [m["reason"] for m in row_of(com111, lecture["kemi"])["manual_marks"]] == [
        "Her name was on page two"
    ]


def test_the_summary_keeps_corrections_of_a_class_session_voided_afterwards(
    central_pc, hod, capture_device, lecture, clock
):
    session = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    correct(central_pc, hod, session["id"], lecture["kemi"], "present", "Signed the register")
    void(central_pc, hod, session["id"], "Opened by mistake")

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    [kept] = row_of(com111, lecture["kemi"])["corrections"]
    assert (kept["reason"], kept["void"]) == ("Signed the register", True)
    assert row_of(com111, lecture["kemi"])["present"] == 0


# --- Make-up lectures (#28) ---------------------------------------------------------------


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


def test_the_class_sessions_list_flags_one_imported_after_its_lecture_was_typed_in_on_paper(
    central_pc, hod, capture_device, lecture, clock
):
    session = opened(capture_device, lecture)
    clock.advance(minutes=90)
    close(capture_device, session)
    clock.advance(hours=2)
    paper = enter_paper(central_pc, hod, lecture, [lecture["ngozi"]]).json()
    scanned = imported(central_pc, hod, session_file(capture_device, session))["class_session"]

    listed = {
        s["id"]: s["paper_duplicate_of"]
        for s in central_pc.get(
            f"/api/semesters/{lecture['semester']}/held-class-sessions", headers=hod
        ).json()
    }

    assert listed == {
        scanned["id"]: {
            "id": paper["id"],
            "opened_at": paper["opened_at"],
            "closed_at": paper["closed_at"],
        },
        paper["id"]: None,
    }
    void(central_pc, hod, scanned["id"], "Typed in on paper already")
    after = central_pc.get(
        f"/api/semesters/{lecture['semester']}/held-class-sessions", headers=hod
    ).json()
    assert [s["paper_duplicate_of"] for s in after] == [None, None]
