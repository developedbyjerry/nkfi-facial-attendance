# NKFI Attendance

Offline facial attendance for the Nigeria-Korea Friendship Institute, Lokoja. One Central PC holds the master record, and Lecturers' laptops run Class Sessions as Capture Devices, handing Session Files back. Start with [`intent/intent.md`](intent/intent.md). The spec is [issue #2](https://github.com/developedbyjerry/nkfi-facial-attendance/issues/2). Read [`plan.md`](plan.md) before adding a file: it says which folder each ticket fills and the module rules. Commands are in [`README.md`](README.md) and the `scripts` of `ui/package.json`.

## Ground rules

- **Offline at runtime.** Everything the app uses ships inside it: no CDN, web fonts, telemetry or update checks. Fonts are Windows system fonts. Downloads happen only in developer scripts (`scripts/fetch_models.py`, `scripts/build_release.py`).
- **Localhost only.** The server binds to `127.0.0.1`. Data leaves a machine only as a file the user carries (Session File, Capture Pack, export, backup). The one exception is the opt-in Off-site Copy, the already-encrypted backup uploaded to Supabase (ADR-0008).
- **The Central PC is the master record** (ADR-0001). A Capture Device's data becomes official only when its Session File is imported.
- **Every face-model call goes through `FaceEngine`** (ADR-0002), and every stored vector records its `model_version`.
- **The repo is public.** Commit only synthetic data. Real face photos stay in `test_images/`, attendance in `data/`, and model files in `face/models/`. All three are git-ignored. PINs and secrets never appear in code, logs or error messages.

## Domain language

[`GLOSSARY.md`](GLOSSARY.md) is the vocabulary for code, tests, UI copy, commits and PRs: `ClassSession`, `AttendanceMark`, `CourseRegistration`, `FaceEnrollment`, `HOD PIN`. Each entry's _Avoid_ list names words already taken. "Session" alone is reserved for Class Session, so an HOD's sign-in is a **login** (`/api/logins`). When a new concept appears, add it to the glossary in the same PR.

## Python

- Python 3.11. Ruff (format and lint) and Pyright (standard mode) must be clean. Config lives in `pyproject.toml`.
- Full type hints and `from __future__ import annotations` in every module.
- `service.py` holds domain logic and SQL and raises domain exceptions (`WrongPin`, `UnknownDepartment`). `routes.py` turns them into HTTP status codes with a fix-it message: `raise HTTPException(409, "…") from None`.
- Domain values are frozen dataclasses. Pydantic models appear only in `routes.py`/`models.py`, at the HTTP edge.
- SQL is plain `sqlite3` with `?` parameters, inside the owning module's `service.py`. Each connection is a `with db.connect()` transaction. Schema changes go in a new numbered file in `db/migrations/`, and a migration that has shipped is never edited: Central PCs upgrade in place.
- Records outside the HOD's Department answer 404, as if they don't exist. Three exceptions: a Department sees and registers the Students of every Department its Course is taught to (for General Studies, every Department's; ADR-0004), and a Look-alike warning names and shows an enrolled Student from any Department.
- Time comes from the injected `Clock` (`clock.now()`), so tests can move it. Times are stored as ISO-8601 UTC strings.
- Anything slow or environmental is injected through `create_app(...)` or a `deps.py` dependency, never global: the clock, the Face Engine, the scrypt cost, durable writes.
- Secrets: salted scrypt hashes, `hmac.compare_digest`, `secrets.token_urlsafe`. Store only a hash of a login token.

## Tests

- Write the test first, watch it go red, then make it green.
- Python tests drive the HTTP API through `TestClient` with the `client`/`central_pc` fixtures. Swap in fakes (`FakeClock`, `FakeFaceEngine`) rather than mocks. One file per module, `tests/api/test_<module>.py`. Developer scripts are tested in `tests/scripts/`, calling their functions with small stand-ins for downloads, pip and Node.
- A test name states the behaviour in domain words: `test_repeated_wrong_pins_lock_the_department_for_a_while`.
- Every acceptance criterion in the ticket has a test.
- The suite stays tight, a fraction of a second per test. The fixtures use a cheap scrypt cost and skip disk syncs, and one test covers the production settings. New slow dependencies get the same treatment.
- Real-model tests carry `@pytest.mark.real_model` and skip when `test_images/` is missing. CI never runs them.
- UI tests (Vitest and Testing Library) sit next to the file they test (`PinField.test.ts`) and check what the HOD sees and types.

## UI (Svelte 5 + TypeScript)

- Runes only: `$state`, `$derived`, `$props`, `$bindable`. Callback props (`onDone`) carry events.
- One component per screen in `views/`, reusable pieces in `components/`. `App.svelte` alone decides which screen shows.
- `lib/api.ts` is the only code that calls `fetch`. Add one typed function per endpoint.
- Colours, fonts and spacing come from `styles/tokens.css` variables. Component styles live in the component's `<style>`, and `base.css` holds only global elements and shared patterns such as `.register` and `.actions`.
- Keep the NKFI identity: the crest navy masthead with its Nigeria-Korea friendship band, the paper register (ruled lines, red margin rule) and boxed PIN entry. A new screen reuses these patterns before inventing new ones.
- Copy is sentence case and in the glossary's words. A button says what it does ("Set PIN and log in"). An error says what happened and how to fix it.
- Every input has a `<label>`, focus is always visible, a busy button is `disabled`, and motion respects `prefers-reduced-motion`.
- Prettier, ESLint and `svelte-check` must be clean. Look at every UI change in a browser before opening the PR.

## Workflow

- One branch per ticket, `feat/<issue>-<slug>`, off an up-to-date `main`. The PR body follows the `pr` skill and says `Closes #N`.
- Commit messages say why, in the imperative.
- Done means: CI is green (both jobs), every acceptance criterion is tested, the UI has been checked in a browser, and `GLOSSARY.md`, ADRs and `plan.md` match what was built.

## Agent skills

### Issue tracker

Issues and specs for this repo live as GitHub issues (uses the `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical triage labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout: root `GLOSSARY.md` + `docs/adr/`. See `docs/agents/domain.md`.
