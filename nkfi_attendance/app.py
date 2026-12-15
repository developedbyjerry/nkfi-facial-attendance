"""The localhost app: HTTP API plus the browser UI."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from nkfi_attendance.access import Access, LockedOut, PinAlreadySet, WrongPin
from nkfi_attendance.clock import Clock, SystemClock
from nkfi_attendance.db import Database
from nkfi_attendance.deps import (
    CENTRAL_PC,
    current_department,
    get_access,
    get_clock,
    get_db,
    get_face_engine,
    get_role,
    get_token,
    own_department,
    require_central_pc,
)
from nkfi_attendance.face_engine import FaceEngine, NoFaceEngine

STATIC = Path(__file__).parent / "static"

DEPARTMENTS = [
    ("CS", "Computer Science"),
    ("EE", "Electrical Engineering"),
    ("WLD", "Welding"),
    ("AME", "Automotive Mechatronics"),
    ("GNS", "General Studies"),
]

Pin = Annotated[str, StringConstraints(pattern=r"^\d{4}$")]


class SetupRequest(BaseModel):
    role: Literal["central_pc"]


class PinRequest(BaseModel):
    pin: Pin


class LoginRequest(BaseModel):
    department: str
    pin: str


class PinChangeRequest(BaseModel):
    current_pin: str
    new_pin: Pin


def create_app(
    data_dir: Path,
    clock: Clock | None = None,
    face_engine: FaceEngine | None = None,
) -> FastAPI:
    app = FastAPI(title="NKFI Attendance", docs_url=None, redoc_url=None)
    app.state.db = Database(data_dir / "attendance.db")
    app.state.clock = clock or SystemClock()
    app.state.face_engine = face_engine or NoFaceEngine()

    def department_row(db: Database, code: str):
        with db.connect() as conn:
            row = conn.execute("SELECT code, name, pin_hash FROM departments WHERE code = ?", (code,)).fetchone()
        if row is None:
            raise HTTPException(404, "No such Department")
        return row

    @app.get("/api/health")
    def health(face_engine: FaceEngine = Depends(get_face_engine)):
        return {"status": "ok", "face_engine": face_engine.model_version}

    # --- First-run setup ------------------------------------------------

    @app.get("/api/setup")
    def setup_status(role: str | None = Depends(get_role)):
        return {"configured": role is not None, "role": role}

    @app.post("/api/setup", status_code=201)
    def setup(body: SetupRequest, db: Database = Depends(get_db), role: str | None = Depends(get_role)):
        if role is not None:
            raise HTTPException(409, "This machine is already set up")
        with db.connect() as conn:
            conn.execute("INSERT INTO machine (key, value) VALUES ('role', ?)", (body.role,))
            if body.role == CENTRAL_PC:
                conn.executemany("INSERT INTO departments (code, name) VALUES (?, ?)", DEPARTMENTS)
        return {"role": body.role}

    # --- Departments and HOD PINs -----------------------------------------

    @app.get("/api/departments", dependencies=[Depends(require_central_pc)])
    def list_departments(db: Database = Depends(get_db)):
        with db.connect() as conn:
            rows = conn.execute("SELECT code, name, pin_hash FROM departments ORDER BY rowid").fetchall()
        return [{"code": r["code"], "name": r["name"], "has_pin": r["pin_hash"] is not None} for r in rows]

    @app.put("/api/departments/{code}/pin", status_code=204, dependencies=[Depends(require_central_pc)])
    def set_initial_pin(code: str, body: PinRequest, db: Database = Depends(get_db), access: Access = Depends(get_access)):
        department_row(db, code)
        try:
            access.set_initial_pin(code, body.pin)
        except PinAlreadySet:
            raise HTTPException(409, "This Department already has an HOD PIN. Log in to change it")
        return Response(status_code=204)

    @app.get("/api/departments/{code}")
    def get_department(code: str = Depends(own_department), db: Database = Depends(get_db)):
        row = department_row(db, code)
        return {"code": row["code"], "name": row["name"]}

    @app.post("/api/departments/{code}/pin/change", status_code=204)
    def change_pin(
        body: PinChangeRequest,
        code: str = Depends(own_department),
        token: str = Depends(get_token),
        access: Access = Depends(get_access),
        clock: Clock = Depends(get_clock),
    ):
        try:
            access.change_pin(code, body.current_pin, body.new_pin, keep_token=token, now=clock.now())
        except LockedOut:
            raise HTTPException(429, "Too many wrong PINs. Try again in a few minutes")
        except WrongPin:
            raise HTTPException(401, "Current PIN is wrong")
        return Response(status_code=204)

    # --- HOD logins -------------------------------------------------------

    @app.post("/api/sessions", dependencies=[Depends(require_central_pc)])
    def log_in(body: LoginRequest, db: Database = Depends(get_db), access: Access = Depends(get_access), clock: Clock = Depends(get_clock)):
        with db.connect() as conn:
            known = conn.execute("SELECT 1 FROM departments WHERE code = ?", (body.department,)).fetchone()
        if not known:
            raise HTTPException(401, "Wrong Department or PIN")
        try:
            token = access.log_in(body.department, body.pin, clock.now())
        except LockedOut:
            raise HTTPException(429, "Too many wrong PINs. Try again in a few minutes")
        except WrongPin:
            raise HTTPException(401, "Wrong Department or PIN")
        return {"token": token, "department": body.department}

    @app.delete("/api/sessions", status_code=204)
    def log_out(_: str = Depends(current_department), token: str = Depends(get_token), access: Access = Depends(get_access)):
        access.log_out(token)
        return Response(status_code=204)

    @app.get("/api/me")
    def me(code: str = Depends(current_department), db: Database = Depends(get_db)):
        row = department_row(db, code)
        return {"department": {"code": row["code"], "name": row["name"]}}

    # --- Browser UI -------------------------------------------------------

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
