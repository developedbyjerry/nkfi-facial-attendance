# plan.md: where everything lives

The v1 spec is [issue #2](https://github.com/developedbyjerry/nkfi-facial-attendance/issues/2), and its tickets are issues #4–#18. GitHub is the only copy of both. This file maps them onto the folder layout. Read it before adding a file, and update it in the same PR when the layout changes.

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
├── skills-lock.json               # agent skills pinned for this repo
├── .gitattributes · .gitignore
├── .github/workflows/ci.yml       # python job (Windows) + ui job; both must pass
├── assets/brand/                  # original crest and flag images, not served
├── docs/
│   ├── adr/                       # architecture decision records
│   └── agents/                    # issue tracker, triage labels, domain docs
├── intent/intent.md
├── scripts/                       # (later)
│   ├── fetch_models.py            # (later, #4) download YuNet + SFace ONNX, check sha256
│   └── build_release.py           # (later, #18) self-contained Windows zip
│
├── nkfi_attendance/               # the Python app (FastAPI on 127.0.0.1)
│   ├── __main__.py                # launcher: --data-dir, --port, opens the browser
│   ├── app.py                     # create_app(): wires settings, includes every router, serves the UI
│   ├── deps.py                    # shared FastAPI dependencies: db, clock, face engine, HOD auth
│   ├── clock.py                   # Clock protocol + SystemClock
│   ├── db/
│   │   ├── database.py            # Database: one SQLite file per machine
│   │   ├── migrate.py             # (later, #6) apply numbered migrations, track schema_version
│   │   └── migrations/            # (later, #6) 0001_initial.sql, 0002_….sql
│   ├── machine/                   # first-run setup: this computer's role
│   ├── access/                    # HOD PIN, HOD logins, lockout; Lecturer PIN (#6)
│   ├── directory/                 # Departments; Semester, Course, Lecturer, Course Registration (#6); Student (#7); Promotion (#16)
│   ├── face/
│   │   ├── engine.py              # FaceEngine protocol, FaceObservation, NoFaceEngine
│   │   ├── yunet_sface.py         # (later, #4/#7) the real adapter (ADR-0002)
│   │   ├── matcher.py             # (later, #9/#11) match thresholds, uncertain matches
│   │   ├── liveness.py            # (later, #10) head-turn Liveness Check
│   │   └── models/                # (later) ONNX files, git-ignored, fetched by script
│   ├── enrollment/                # (later, #7) Face Enrollment
│   ├── devices/                   # (later, #8) Capture Device registration, Capture Pack
│   ├── class_sessions/            # (later, #9, #11) Class Session, Attendance Mark, Manual Mark
│   ├── session_files/             # (later, #12) Session File export and handover
│   ├── corrections/               # (later, #14) Correction, Void and Paper Class Sessions
│   ├── reports/                   # (later, #13, #15) Attendance Rate, Exam Eligibility, Excel/PDF, Verification Codes
│   ├── backup/                    # (later, #17) daily USB backup and restore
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
│       │   └── notice.svelte.ts   # the shared status line
│       ├── components/            # reusable pieces: Masthead, Notice, PinField, …
│       └── views/                 # one component per screen: Setup, Departments, PinEntry, Home, ChangePin, …
│
├── tests/                         # pytest
│   ├── conftest.py                # client fixtures: fake clock, fake Face Engine, cheap test settings
│   ├── fakes.py                   # FakeClock, FakeFaceEngine
│   ├── api/test_<module>.py       # one file per module, driven through the HTTP API
│   └── real_model/                # (later, #4) @pytest.mark.real_model; skipped without test_images/
├── test_images/                   # git-ignored real photos for real-model tests; never committed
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
- A module uses another module only through that module's `service.py`, never its `routes.py`, and never by querying its tables. For example, `access` asks `directory.service.get_department`.
- `face/` is the only code that touches model files or ONNX Runtime (ADR-0002).
- `app.py` includes the routers and nothing else. No route logic lives there.

## Tickets and the folders they fill

| Ticket | Builds | Folders |
| --- | --- | --- |
| #4 | Face model timing and accuracy test | `scripts/fetch_models.py`, `face/yunet_sface.py`, `tests/real_model/` |
| #5 ✅ | Central PC setup, HOD PIN | `machine/`, `access/`, `directory/` (Departments) |
| #6 | Semester, Courses, Lecturers, Course Registrations | `db/migrate.py` + `migrations/` **first**, then `directory/`, `access/` (Lecturer PIN) |
| #7 | Students, Face Enrollment | `directory/` (Student), `enrollment/`, `face/` |
| #8 | Capture Device registration, Capture Pack | `devices/` |
| #9 | Run a Class Session | `class_sessions/`, `face/matcher.py` |
| #10 | Head-turn Liveness Check | `face/liveness.py` |
| #11 | Uncertain matches, unknown faces, Manual Marks | `class_sessions/`, `face/matcher.py` |
| #12 | Session File handover | `session_files/` |
| #13 | Attendance Rate, Exam Eligibility | `reports/` |
| #14 | Corrections, Void and Paper Class Sessions | `corrections/` |
| #15 | Excel/PDF exports, Verification Codes | `reports/` |
| #16 | Promotion, Student departure | `directory/` |
| #17 | Daily USB backup and restore | `backup/` |
| #18 | Self-contained Windows release | `scripts/build_release.py` |

Each ticket also adds its screens to `ui/src/views/`, its endpoints to `ui/src/lib/api.ts`, and its tests to `tests/api/test_<module>.py`.

## Planned, not built yet

- **Migrations (start of #6).** The schema is currently `CREATE TABLE IF NOT EXISTS` in `db/database.py`. Before #6 adds tables, move it to `db/migrations/0001_initial.sql`. A runner applies the numbered files in order and records `schema_version`. A Central PC that has already been set up must upgrade in place without losing data, so every schema change after that is a new file.
- **Locked dependencies (#18).** The release pins exact Python versions with `pip-tools` (`requirements.lock`), and `ui/package-lock.json` already pins the UI. The release zip bundles the built UI, so the Central PC never needs Node.
- **Real-model checks (#4).** These are the first `real_model` tests. They need the user's local photos in `test_images/` and are never run in CI.
