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

## Building the release

A release is one zip for the Central PC and Lecturers' laptops: embedded Python 3.11, every dependency, the built screens, both face models and `start_app.bat`. Unzipping it and double-clicking `start_app.bat` starts the app with no Python, no Node and no internet. Its `README.txt` tells the HOD how to start it, where attendance is kept and how to move to a newer release.

Build it on Windows, with the developer copy set up as above and internet on:

```powershell
.venv\Scripts\python -m scripts.build_release
```

This writes `dist\nkfi-attendance-<version>-windows.zip`. The script:

1. Builds the screens (`npm ci`, `npm run build`). Pass `--skip-ui` to use the screens already built.
2. Fetches the face models (`scripts/fetch_models.py`) and the Windows embeddable Python 3.11.9 from python.org. Each is checked against the sha256 pinned in the scripts and kept in `build\downloads`.
3. Installs the dependencies from `requirements.lock`: Windows wheels only, each checked against its hash.
4. Copies `msvcp140.dll` and `msvcp140_1.dll` from this PC's `System32` next to `python.exe`. ONNX Runtime needs them, and a clean Windows PC may not have them. The build stops if they're missing: install the Microsoft Visual C++ Redistributable (x64) and build again.
5. Adds the face models' licences from `assets/licences` to the release's `licences` folder.
6. Starts the finished release once with a bare environment, checks that it loads the face models with the Visual C++ DLLs from beside `python.exe` and serves its first page, then zips it.

After a dependency changes in `pyproject.toml`, regenerate the lock:

```powershell
.venv\Scripts\python -m piptools compile --generate-hashes --strip-extras --allow-unsafe -o requirements.lock pyproject.toml
```

Pushing a tag that matches the version in `pyproject.toml` (`v0.1.0`) makes the `release` workflow build the zip and attach it to a GitHub release. Before announcing a release, unzip it on a Windows PC without Python, with the network off, and double-click `start_app.bat`.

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
