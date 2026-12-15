# nkfi-facial-attendance

Offline-first facial attendance for NKFI's National Diploma programmes. A Central PC holds the master record, and Lecturers' laptops run Class Sessions offline as Capture Devices.

- What it's for and what v1 must do: [`intent/intent.md`](intent/intent.md)
- The domain language: [`GLOSSARY.md`](GLOSSARY.md)
- Architecture decisions: [`docs/adr/`](docs/adr/)
- The v1 spec and its tickets: [GitHub issue #2](https://github.com/developedbyjerry/nkfi-facial-attendance/issues/2)

## Running it (developer copy)

You need Python 3.11 or newer on Windows.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

Then double-click `start_app.bat`. It starts the app on `http://127.0.0.1:8765/` and opens it in your browser. Attendance data is kept in the `data` folder next to `start_app.bat`, which is never committed.

The release zip, with Python bundled so nothing needs installing, comes later (issue #18).

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

Tests drive the app's HTTP API in-process, with a fake Face Engine and a fake clock swapped in through FastAPI dependency overrides. They need no webcam and no model files. CI runs them on every pull request.
