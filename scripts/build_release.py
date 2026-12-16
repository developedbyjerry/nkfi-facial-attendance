"""Build the self-contained Windows release (#18): one zip with embedded Python, every
dependency, the built screens, both face models and start_app.bat.

A developer script, run on a Windows PC with internet, Python 3.11 and Node.js 22, from the
repository root:

    python -m scripts.build_release

It builds the screens, fetches the face models and the embedded Python (each checked
against its pinned sha256), installs the locked dependencies from requirements.lock,
starts the finished release once to check it serves its first page and loads the face
models, then writes dist/nkfi-attendance-<version>-windows.zip. The release itself never
downloads anything: on the Central PC it needs no Python, no Node and no internet.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from scripts import fetch_models
from scripts.fetch_models import Model

ROOT = Path(__file__).resolve().parent.parent
APP_PACKAGE = ROOT / "nkfi_attendance"
LOCK_FILE = ROOT / "requirements.lock"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"


class ReleaseError(Exception):
    """Something the release needs is missing or isn't the pinned file."""


@dataclass(frozen=True)
class PinnedDownload:
    name: str
    url: str
    sha256: str


# The last 3.11 release with Windows binaries. Its python.exe is signed by the Python
# Software Foundation; the sha256 was taken from that checked download.
EMBEDDED_PYTHON = PinnedDownload(
    "python-3.11.9-embed-amd64.zip",
    "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip",
    "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b",
)

# ONNX Runtime links against the Visual C++ runtime. The embedded Python brings
# vcruntime140 and vcruntime140_1 but not these two, and a clean Windows PC may not have
# them, so the release carries them beside python.exe (Microsoft allows them to be shipped
# with an app).
RUNTIME_DLL_NAMES = ("msvcp140.dll", "msvcp140_1.dll")


@dataclass(frozen=True)
class ReleaseInputs:
    embedded_python: Path  # the embeddable-package zip from python.org
    app_package: Path  # nkfi_attendance/, with the screens built into static/app/
    models_dir: Path
    models: Sequence[Model]
    runtime_dlls: Sequence[Path]
    launcher: Path  # start_app.bat
    licence: Path
    notices: Sequence[Path]  # the face models' licences, which travel with the models


README = """\
NKFI Attendance {version}

To start the app, double-click start_app.bat. A black window opens, then the app opens in
your web browser at http://127.0.0.1:8765/. Keep the black window open while you use the
app: closing it stops the app.

Nothing needs installing, and the app needs no internet.

Attendance is kept in the "data" folder next to start_app.bat. Never delete it. Back it up
to the Backup Drive from the Backups screen.

To move to a newer release: close the app, unzip the new release, copy the "data" folder
into the new folder beside its start_app.bat, then start the new one.
"""


def check(inputs: ReleaseInputs) -> None:
    for model in inputs.models:
        if not fetch_models.is_valid(inputs.models_dir / model.name, model):
            raise ReleaseError(
                f"{model.name} is missing or isn't the pinned file. "
                "Run python scripts/fetch_models.py, then build again"
            )
    if not (inputs.app_package / "static" / "app" / "index.html").is_file():
        raise ReleaseError("The screens aren't built. Run npm ci and npm run build in ui")
    for dll in inputs.runtime_dlls:
        if not dll.is_file():
            raise ReleaseError(
                f"{dll.name} isn't on this PC, and ONNX Runtime needs it. Install the "
                "Microsoft Visual C++ Redistributable (x64) on this PC, then build again"
            )


def assemble(
    inputs: ReleaseInputs,
    release_dir: Path,
    install_packages: Callable[[Path], None],
    version: str,
) -> None:
    """Lay out the release in `release_dir`, which must not exist yet."""
    check(inputs)
    release_dir.mkdir(parents=True)
    python_dir = release_dir / "python"
    with zipfile.ZipFile(inputs.embedded_python) as archive:
        archive.extractall(python_dir)
    _find_packages_only_inside(python_dir)
    for dll in inputs.runtime_dlls:
        shutil.copy2(dll, python_dir / dll.name)

    site_packages = python_dir / "Lib" / "site-packages"
    site_packages.mkdir(parents=True)
    install_packages(site_packages)
    app = site_packages / "nkfi_attendance"
    shutil.copytree(
        inputs.app_package,
        app,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.onnx", "*.part"),
    )
    (app / "face" / "models").mkdir(parents=True, exist_ok=True)
    for model in inputs.models:
        shutil.copy2(inputs.models_dir / model.name, app / "face" / "models" / model.name)

    shutil.copy2(inputs.launcher, release_dir / "start_app.bat")
    shutil.copy2(inputs.licence, release_dir / "LICENSE.txt")
    (release_dir / "licences").mkdir()
    for notice in inputs.notices:
        shutil.copy2(notice, release_dir / "licences" / notice.name)
    (release_dir / "README.txt").write_text(README.format(version=version))


def _find_packages_only_inside(python_dir: Path) -> None:
    """The ._pth file is the embedded Python's whole search path: it ignores PYTHONPATH,
    the registry and any other Python on the PC."""
    (pth,) = python_dir.glob("python3*._pth")
    stdlib = pth.with_suffix(".zip").name
    pth.write_text(f"{stdlib}\n.\nLib\\site-packages\n")


def write_zip(release_dir: Path, out_dir: Path) -> Path:
    """Zip `release_dir` as one top-level folder of the same name."""
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{release_dir.name}-windows.zip"
    partial = zip_path.with_suffix(".part")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(release_dir.rglob("*")):
            if path.is_file():
                archive.write(
                    path, f"{release_dir.name}/{path.relative_to(release_dir).as_posix()}"
                )
    partial.replace(zip_path)
    return zip_path


def fetch_pinned(item: PinnedDownload, cache_dir: Path, read_url: Callable[[str], bytes]) -> Path:
    """Download `item` into `cache_dir` once, refusing anything that isn't the pinned file."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / item.name
    if target.is_file() and _sha256(target.read_bytes()) == item.sha256:
        return target
    content = read_url(item.url)
    if _sha256(content) != item.sha256:
        raise ReleaseError(
            f"{item.name}: the download doesn't match its pinned sha256. Nothing was kept"
        )
    target.write_bytes(content)
    return target


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _read_url(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as response:  # noqa: S310 - pinned https URL
        return response.read()


def _run(command: Sequence[str | Path], cwd: Path = ROOT) -> None:
    print("  >", " ".join(str(part) for part in command))
    subprocess.run([str(part) for part in command], cwd=cwd, check=True)  # noqa: S603


def build_ui() -> None:
    npm = shutil.which("npm")
    if npm is None:
        raise ReleaseError(
            "Node.js isn't installed, so the screens can't be built. Install Node.js 22"
        )
    _run([npm, "ci"], cwd=ROOT / "ui")
    _run([npm, "run", "build"], cwd=ROOT / "ui")


def pip_install(site_packages: Path) -> None:
    """Install the locked Windows wheels for Python 3.11, each checked against its hash."""
    _run(
        [
            sys.executable, "-m", "pip", "install",
            "--require-hashes", "--no-deps", "--no-compile", "--disable-pip-version-check",
            "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.11",
            "--implementation", "cp", "--abi", "cp311",
            "--target", site_packages, "-r", LOCK_FILE,
        ]
    )  # fmt: skip


# Loads the face models, then checks each Visual C++ DLL came from beside python.exe. The
# build PC has them in System32 too, so this is what shows a clean PC will find them.
PROBE = f"""
import ctypes, sys
from pathlib import Path
from nkfi_attendance.face.yunet_sface import YuNetSFace
YuNetSFace()
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GetModuleHandleW.restype = ctypes.c_void_p
kernel32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
for name in {RUNTIME_DLL_NAMES!r}:
    handle = kernel32.GetModuleHandleW(name)
    path = ctypes.create_unicode_buffer(1024)
    kernel32.GetModuleFileNameW(handle, path, 1024)
    if not handle or Path(path.value).parent != Path(sys.executable).parent:
        sys.exit(f"{{name}} was loaded from {{path.value or 'nowhere'}}, not from the release")
"""


def verify(release_dir: Path) -> None:
    """Start the release with a bare environment, as on a PC without Python, and check it
    loads the face models and serves its first page."""
    python = release_dir / "python" / "python.exe"
    system_root = _system_root()
    env = {
        "PYTHONDONTWRITEBYTECODE": "1",  # the zip ships the release as laid out
        "SystemRoot": system_root,
        "PATH": rf"{system_root}\System32;{system_root}",
        "TEMP": tempfile.gettempdir(),
        "TMP": tempfile.gettempdir(),
    }
    subprocess.run([str(python), "-c", PROBE], cwd=release_dir, env=env, check=True)  # noqa: S603

    with tempfile.TemporaryDirectory() as data_dir:
        port = _free_port()
        server = subprocess.Popen(  # noqa: S603
            [str(python), "-m", "nkfi_attendance", "--no-browser", "--data-dir", data_dir,
             "--port", str(port)],
            cwd=release_dir,
            env=env,
        )  # fmt: skip
        try:
            _wait_for_first_page(f"http://127.0.0.1:{port}/", server)
        finally:
            server.terminate()
            server.wait(timeout=30)


def _system_root() -> str:
    return os.environ.get("SYSTEMROOT", r"C:\Windows")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _wait_for_first_page(url: str, server: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise ReleaseError(f"The release stopped as it started (exit code {server.returncode})")
        try:
            with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 - localhost
                if response.status == 200 and b"<" in response.read():
                    return
        except OSError:
            time.sleep(0.5)
    raise ReleaseError(f"The release didn't answer at {url} within 90 seconds")


def project_version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m scripts.build_release")
    parser.add_argument("--skip-ui", action="store_true", help="use the screens already built")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]  # keep pip's lines in order
    if sys.platform != "win32":
        sys.exit("Build the release on Windows: it starts the finished release to check it")

    version = project_version()
    release_dir = BUILD_DIR / f"nkfi-attendance-{version}"
    system32 = Path(_system_root()) / "System32"
    try:
        if not args.skip_ui:
            print("Building the screens")
            build_ui()
        print("Fetching the face models")
        fetch_models.main()
        print("Fetching the embedded Python")
        embedded = fetch_pinned(EMBEDDED_PYTHON, BUILD_DIR / "downloads", _read_url)
        inputs = ReleaseInputs(
            embedded_python=embedded,
            app_package=APP_PACKAGE,
            models_dir=fetch_models.MODELS_DIR,
            models=fetch_models.MODELS,
            runtime_dlls=tuple(system32 / name for name in RUNTIME_DLL_NAMES),
            launcher=ROOT / "start_app.bat",
            licence=ROOT / "LICENSE",
            notices=tuple(sorted((ROOT / "assets" / "licences").glob("*.txt"))),
        )
        print(f"Laying out {release_dir.relative_to(ROOT)}")
        shutil.rmtree(release_dir, ignore_errors=True)
        assemble(inputs, release_dir, install_packages=pip_install, version=version)
        print("Starting the release once to check it")
        verify(release_dir)
        zip_path = write_zip(release_dir, DIST_DIR)
    except (ReleaseError, subprocess.CalledProcessError) as error:
        sys.exit(f"The release wasn't built: {error}")
    print(f"Built {zip_path.relative_to(ROOT)} ({zip_path.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
