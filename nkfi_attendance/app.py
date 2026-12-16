"""The localhost app: each module's HTTP API, plus the built Svelte UI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from nkfi_attendance.access.routes import router as access_router
from nkfi_attendance.access.service import DEFAULT_SCRYPT_COST
from nkfi_attendance.backup.offsite import OffsiteFactory, SupabaseStorage
from nkfi_attendance.backup.routes import router as backup_router
from nkfi_attendance.backup.service import BackupTimer
from nkfi_attendance.class_sessions.routes import router as class_sessions_router
from nkfi_attendance.clock import Clock, SystemClock
from nkfi_attendance.corrections.routes import router as corrections_router
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import get_face_engine
from nkfi_attendance.devices.keystore import KeyStore, default_key_store
from nkfi_attendance.devices.routes import router as devices_router
from nkfi_attendance.devices.service import OpenedPacks
from nkfi_attendance.directory.routes import router as directory_router
from nkfi_attendance.enrollment.routes import router as enrollment_router
from nkfi_attendance.enrollment.service import EnrollmentRules
from nkfi_attendance.face.engine import FaceEngine, NoFaceEngine
from nkfi_attendance.face.liveness import LivenessChecks, LivenessRules
from nkfi_attendance.face.matcher import MatchRules
from nkfi_attendance.machine.routes import router as machine_router
from nkfi_attendance.reports.pdf import WINDOWS_FONTS
from nkfi_attendance.reports.routes import router as reports_router
from nkfi_attendance.session_files.routes import router as session_files_router
from nkfi_attendance.timetable.routes import router as timetable_router

# `npm run build` in ui/ writes the UI here. It is git-ignored; CI and releases build it.
UI_DIR = Path(__file__).parent / "static" / "app"

UI_NOT_BUILT = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>NKFI Attendance</title></head>
<body style="font-family: 'Segoe UI', sans-serif; margin: 3rem;">
<h1>NKFI Attendance</h1>
<p>The screens haven't been built yet. In the <code>ui</code> folder, run
<code>npm ci</code> and then <code>npm run build</code>, and reload this page.</p>
</body></html>"""


class BuiltUi(StaticFiles):
    """The built UI. index.html names the bundle of the day, so the browser checks it on
    every visit and an upgraded app shows at once; the bundles are named by their content,
    so they are kept for good."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if Path(path).parts[:1] == ("assets",):  # a Windows path here, so not "assets/"
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(
    data_dir: Path,
    clock: Clock | None = None,
    face_engine: FaceEngine | None = None,
    scrypt_cost: int = DEFAULT_SCRYPT_COST,
    durable_writes: bool = True,
    enrollment_rules: EnrollmentRules | None = None,
    key_store: KeyStore | None = None,
    match_rules: MatchRules | None = None,
    liveness_rules: LivenessRules | None = None,
    sheet_fonts: Path | None = WINDOWS_FONTS,
    ui_dir: Path = UI_DIR,
    backup_check_seconds: float | None = 300,
    offsite: OffsiteFactory = SupabaseStorage,
    offsite_in_background: bool = True,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.backup_timer.start()
        yield
        app.state.backup_timer.stop()

    app = FastAPI(title="NKFI Attendance", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.db = Database(data_dir / "attendance.db", durable=durable_writes)
    app.state.clock = clock or SystemClock()
    app.state.face_engine = face_engine or NoFaceEngine()
    app.state.scrypt_cost = scrypt_cost
    app.state.enrollment_rules = enrollment_rules or EnrollmentRules()
    app.state.key_store = key_store or default_key_store()
    app.state.match_rules = match_rules or MatchRules()
    app.state.opened_packs = OpenedPacks()
    app.state.liveness_checks = LivenessChecks(liveness_rules or LivenessRules())
    app.state.sheet_fonts = sheet_fonts
    app.state.backup_timer = BackupTimer(
        app.state.db,
        app.state.clock,
        offsite,
        every_seconds=backup_check_seconds,
        offsite_in_background=offsite_in_background,
    )

    @app.get("/api/health")
    def health(engine: FaceEngine = Depends(get_face_engine)):
        return {"status": "ok", "face_engine": engine.model_version}

    app.include_router(machine_router)
    app.include_router(directory_router)
    app.include_router(access_router)
    app.include_router(enrollment_router)
    app.include_router(devices_router)
    app.include_router(class_sessions_router)
    app.include_router(timetable_router)
    app.include_router(session_files_router)
    app.include_router(reports_router)
    app.include_router(corrections_router)
    app.include_router(backup_router)

    # Registered last, so every /api route above takes precedence.
    if (ui_dir / "index.html").is_file():
        app.mount("/", BuiltUi(directory=ui_dir, html=True), name="ui")
    else:

        @app.get("/", include_in_schema=False)
        def ui_not_built():
            return HTMLResponse(UI_NOT_BUILT)

    return app
