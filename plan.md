# plan.md: where everything lives

The v1 spec is [issue #2](https://github.com/developedbyjerry/nkfi-facial-attendance/issues/2), and its tickets are issues #4–#18, plus #28 (the Timetable) and #40 (a #14 follow-up). GitHub is the only copy of both. This file maps them onto the folder layout. Read it before adding a file, and update it in the same PR when the layout changes.

Background: [`intent/intent.md`](intent/intent.md) (what v1 must do), [`GLOSSARY.md`](GLOSSARY.md) (the words), [`docs/adr/`](docs/adr/) (decisions that are hard to reverse).

## Folder layout

Entries marked _(later)_ don't exist yet. The ticket named in the comment creates them.

```text
nkfi-facial-attendance/
├── CLAUDE.md                      # coding conventions (agents and humans)
├── GLOSSARY.md                    # domain language: the source of every name
├── README.md                      # setup, running, checks
├── plan.md                        # this file
├── LICENSE
├── pyproject.toml                 # Python deps + Ruff, Pyright, pytest config
├── start_app.bat                  # double-click launcher (developer venv or release Python)
├── requirements.lock              # #18 exact dependency versions and hashes the release installs (pip-tools)
├── skills-lock.json               # agent skills pinned for this repo
├── .gitattributes · .gitignore
├── .github/workflows/ci.yml       # python job (Windows) + ui job; both must pass
├── .github/workflows/release.yml  # a v* tag builds the Windows zip and attaches it to a GitHub release
├── assets/brand/                  # original crest and flag images, not served
├── assets/licences/               # #18 the YuNet (MIT) and SFace (Apache-2.0) licences the release carries
├── docs/
│   ├── adr/                       # architecture decision records
│   └── agents/                    # issue tracker, triage labels, domain docs
├── intent/intent.md
├── scripts/                       # developer scripts; the app never downloads anything
│   ├── fetch_models.py            # download YuNet + SFace ONNX into face/models/, check sha256
│   ├── measure_face_model.py      # #4 timing and accuracy report from test_images/, for the issue
│   └── build_release.py           # #18 self-contained Windows zip: embedded Python, locked wheels, screens, models
│
├── nkfi_attendance/               # the Python app (FastAPI on 127.0.0.1)
│   ├── __main__.py                # launcher: --data-dir, --port, opens the browser
│   ├── app.py                     # create_app(): wires settings, includes every router, serves the UI
│   ├── deps.py                    # shared FastAPI dependencies: db, clock, face engine, HOD auth
│   ├── clock.py                   # Clock protocol + SystemClock
│   ├── fields.py                  # request field types every module shares: Pin, Name
│   ├── db/
│   │   ├── database.py            # Database: one SQLite file per machine
│   │   ├── migrate.py             # applies numbered migrations once each, tracks PRAGMA user_version
│   │   └── migrations/            # 0001_initial.sql, 0002_directory.sql, …
│   ├── machine/                   # first-run setup: this computer's role
│   ├── access/                    # HOD PIN, HOD logins, lockout; Lecturer PIN (#6), checked offline on a Capture Device (#9)
│   ├── directory/                 # Departments, Semesters and the Courses each runs, Courses and who they are taught to (ADR-0004), Lecturers, Students, Course Registrations; Promotion and Departure (#16)
│   ├── face/
│   │   ├── engine.py              # FaceEngine protocol, FaceObservation, NoFaceEngine
│   │   ├── yunet_sface.py         # the real adapter through onnxruntime (ADR-0002)
│   │   ├── vectors.py             # cosine similarity; vectors to and from bytes
│   │   ├── matcher.py             # match bands and their thresholds: confident, borderline, ambiguous, unknown (#11)
│   │   ├── liveness.py            # #10 head-turn Liveness Check, its settings in LivenessRules
│   │   └── models/                # ONNX files, git-ignored, fetched by scripts/fetch_models.py
│   ├── enrollment/                # Face Enrollment: ID check, consent, snapshots, look-alikes
│   ├── devices/                   # #8 Device Registry, Device Key, Capture Pack (ADR-0003); opening the loaded pack (#9)
│   ├── class_sessions/            # #9 Class Session, Attendance Mark; uncertain matches, Manual Mark (#11)
│   ├── timetable/                 # #28 Lecture Slots per Semester; their clash rules; the lectures each slot has had so far
│   ├── session_files/             # #12 Session File: saved and signed on a laptop, imported on the Central PC
│   ├── corrections/               # #14 Correction, Void and Paper Class Sessions (ADR-0005); the Class Sessions stay in session_files/
│   ├── reports/                   # #13 Attendance Rate, Exam Eligibility; #15 Attendance Sheets (sheets.py, excel.py, pdf.py), Verification Codes
│   ├── backup/                    # #17 Backups to the USB Backup Drive at the Backup Interval, the Recovery Key, restore; offsite.py the optional Supabase Off-site Copy
│   └── static/app/                # the built UI (git-ignored; `npm run build` writes it)
│
├── ui/                            # the browser UI: Svelte 5 + TypeScript, built by Vite
│   ├── package.json               # scripts: dev, build, check, lint, format, test
│   ├── vite.config.js             # build output, dev proxy to :8765, Vitest setup
│   ├── index.html
│   ├── public/nkfi-crest.jpg      # served as-is at /nkfi-crest.jpg
│   └── src/
│       ├── main.ts                # mounts App, loads global styles
│       ├── App.svelte             # which screen shows; moves between screens
│       ├── styles/
│       │   ├── tokens.css         # every colour, font and spacing token
│       │   └── base.css           # global elements and shared patterns (page, register, buttons)
│       ├── lib/
│       │   ├── api.ts             # the only module that calls fetch; one typed function per endpoint
│       │   ├── courses.ts · dates.ts · classSessions.ts · reports.ts · corrections.ts  # small pure helpers, each with its .test.ts
│       │   └── notice.svelte.ts   # the shared status line
│       ├── components/            # reusable pieces: Masthead, Notice, PinField, SheetDownloads, …
│       └── views/                 # one component per screen: Setup, Departments, PinEntry, Home, ChangePin, …
│
├── tests/                         # pytest
│   ├── conftest.py                # client fixtures: fake clock, fake Face Engine, cheap test settings; logged-in HODs
│   ├── fakes.py                   # FakeClock, FakeFaceEngine
│   ├── api/test_<module>.py       # one file per module, driven through the HTTP API
│   ├── scripts/                   # developer scripts: test_build_release.py
│   └── real_model/                # @pytest.mark.real_model: the real Face Engine on test_images/
├── test_images/                   # git-ignored real photos for real-model tests; never committed
├── build/ · dist/                 # git-ignored: the release build's downloads and laid-out folder; the zip
└── data/                          # git-ignored attendance database of a developer run
```

## Inside a Python module folder

```text
nkfi_attendance/<module>/
├── __init__.py
├── service.py     # domain logic + SQL. Imports no FastAPI. Raises domain exceptions.
├── routes.py      # APIRouter: request/response models, maps domain exceptions to HTTP status codes
└── models.py      # optional: Pydantic schemas, once routes.py grows past a screenful
```

Dependency rules:

- `routes.py` calls its own `service.py` and the shared `deps.py`.
- A module uses another module only through that module's `service.py`, never its `routes.py`, and never by querying its tables. Its `models.py` may hold the JSON shape of its records for another module's routes to reuse, as `session_files/models.py` does for Class Sessions. For example, `access` asks `directory.service.get_department`.
- `face/` is the only code that touches model files or ONNX Runtime (ADR-0002).
- `app.py` includes the routers and nothing else. No route logic lives there.

## Tickets and the folders they fill

| Ticket | Builds | Folders |
| --- | --- | --- |
| #4 | Face model timing and accuracy test | `scripts/measure_face_model.py`, more `tests/real_model/`; run on the Core i3 with volunteers |
| #5 ✅ | Central PC setup, HOD PIN | `machine/`, `access/`, `directory/` (Departments) |
| #6 ✅ | Semester, Courses, Lecturers, Course Registrations, and the Student record they need | `db/migrate.py` + `migrations/`, `directory/`, `access/` (Lecturer PIN) |
| #7 ✅ | ID check, consent and Face Enrollment for existing Students | `enrollment/`, `face/yunet_sface.py`, `scripts/fetch_models.py`, `tests/real_model/` |
| #8 ✅ | Capture Device registration, Capture Pack | `devices/`, `machine/` (Capture Device role), `directory/` and `enrollment/` (what a pack holds) |
| #9 ✅ | Run a Class Session | `class_sessions/`, `face/matcher.py`, `devices/` (the pack carries the Lecturer PIN's hash) |
| #10 ✅ | Head-turn Liveness Check | `face/liveness.py`, `class_sessions/` scanning, `components/ScanPrompt.svelte` |
| #11 ✅ | Uncertain matches, unknown faces, Manual Marks | `class_sessions/`, `face/matcher.py`, `components/MatchConfirmation.svelte` |
| #12 ✅ | Session File handover | `session_files/`, `class_sessions/` (each Class Session's identity), `devices/crypto.py` (the signing key), `views/SessionFiles.svelte` |
| #13 ✅ | Attendance Rate, Exam Eligibility | `reports/`, `session_files/` (the imported Class Sessions as attendance counts them), `directory/` (a Department's Students on other Departments' Courses, ADR-0004), `views/Attendance.svelte`, `views/AttendanceSummary.svelte` |
| #14 ✅ | Corrections, Void and Paper Class Sessions | `corrections/`, `session_files/` (void and paper state, and the writes corrections asks for), `timetable/` (whether a time is timetabled, shared with `class_sessions/`), `reports/` (voids, paper and Corrections in the summary), `views/ClassSessions.svelte`, `views/HeldClassSession.svelte`, `components/StudentChecklist.svelte` |
| #15 ✅ | Excel/PDF Attendance Sheets, Verification Codes | `reports/` (`sheets.py` what a sheet says, exporting and checking it; `excel.py` and `pdf.py` lay it out; codes and their SQL in `service.py`), `machine/` (the Central PC's secret), `components/SheetDownloads.svelte`, `views/VerificationCodes.svelte` |
| #16 ✅ | Promotion, Student departure | `directory/` (Promotion; Departure, which asks `enrollment/` to delete the face data), `devices/` (via `directory.courses_taught_by`: left out of Capture Packs), `reports/` (no Class Sessions after a Departure count), `views/Students.svelte` |
| #17 ✅ | USB backup at the Backup Interval, restore, Off-site Copy | `backup/` (`service.py` and the Backup Timer, `offsite.py` Supabase Storage), `db/database.py` (dump and replace), `machine/` (the Recovery Key's secret; restore on a fresh machine), `views/Backups.svelte`, `views/Home.svelte` (the warning), `views/Setup.svelte` (restore) |
| #18 ✅ | Self-contained Windows release | `scripts/build_release.py`, `requirements.lock`, `.github/workflows/release.yml`, `tests/scripts/` |
| #40 ✅ | Paper Duplicate warning (a #14 follow-up) | `session_files/` (an imported Class Session overlapping a Paper Class Session typed in alone), `corrections/` and `reports/` (shown on the list and summary), `views/SessionFiles.svelte`, `views/ClassSessions.svelte`, `views/HeldClassSession.svelte`, `views/AttendanceSummary.svelte` |
| #28 ✅ | Semester Timetable and missed lectures | `timetable/` (Lecture Slots, the lectures due), `directory/` (Courses taught to other Departments), `devices/` (the pack carries Lecture Slots), `class_sessions/` (outside the Timetable), `session_files/` (the mark after import), `reports/` (missed lectures), `views/Timetable.svelte`, `views/ClassSessions.svelte` |

Each ticket also adds its screens to `ui/src/views/`, its endpoints to `ui/src/lib/api.ts`, and its tests to `tests/api/test_<module>.py`.

## Planned, not built yet

- **Timing on a Core i3 (#4).** The `real_model` tests from #7 check recognition on local photos in `test_images/<person>/` and are never run in CI. #4's `scripts/measure_face_model.py` times a frame, a head turn and a 50-Student match on the target laptop, measures same-person and different-person similarity (dim light marked by "dim" in a file name), runs filmed head turns in `<person>/turn/` through the Liveness Check, and prints a report for the issue that names nobody.
