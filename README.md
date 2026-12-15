# nkfi-facial-attendance

Offline-first facial attendance for NKFI's National Diploma programmes. A Central PC holds the master record, and Lecturers' laptops run Class Sessions offline as Capture Devices.

- What it's for and what v1 must do: [`intent/intent.md`](intent/intent.md)
- The domain language: [`GLOSSARY.md`](GLOSSARY.md)
- Architecture decisions: [`docs/adr/`](docs/adr/)
- The v1 spec and its tickets: [GitHub issue #2](https://github.com/developedbyjerry/nkfi-facial-attendance/issues/2)

- The folder layout and which ticket builds what: [`plan.md`](plan.md)
- Coding conventions: [`CLAUDE.md`](CLAUDE.md)

## Running it (developer copy)

You need Windows with Python 3.11 (`py -3.11`) and Node.js 22. Node is only for building the screens: the finished app doesn't need it.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
cd ui; npm ci; npm run build; cd ..
```

Then double-click `start_app.bat`. It starts the app on `http://127.0.0.1:8765/` and opens it in your browser. Attendance data is kept in the `data` folder next to `start_app.bat`, which is never committed.

To work on the screens with instant reload, keep the app running and run `npm run dev` in `ui`, then open the address it prints. API calls go through to the app on port 8765.

The release zip, with Python and the built screens bundled so nothing needs installing, comes later (issue #18).

## Checks

```powershell
.venv\Scripts\ruff format . ; .venv\Scripts\ruff check . ; .venv\Scripts\pyright
.venv\Scripts\python -m pytest -q
cd ui; npm run format:check; npm run lint; npm run check; npm test
```

With the models downloaded and volunteers' photos in `test_images/<person>/` (never committed), the `real_model` tests run with `.venv\Scripts\python -m pytest -m real_model`, and this prints the timing and accuracy report for issue #4:

```powershell
.venv\Scripts\python scripts\measure_face_model.py
```

Python tests drive the app's HTTP API in-process, with a fake Face Engine and a fake clock swapped in through FastAPI dependency overrides. They need no webcam and no model files. UI tests run components in a simulated browser. CI runs all of these on every pull request.
