"""The self-contained Windows release (#18): what the zip holds and what the build refuses.

These tests drive `assemble` and `write_zip` with small stand-ins for the embedded Python,
the face models and the installed packages, so they need no network, no Node and no pip.
The real build is checked end to end by `python -m scripts.build_release`, which starts the
finished release and asks it for its first page.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from scripts.build_release import (
    PinnedDownload,
    ReleaseError,
    ReleaseInputs,
    assemble,
    fetch_pinned,
    write_zip,
)
from scripts.fetch_models import Model

DEFAULT_PTH = "python311.zip\n.\n\n# Uncomment to run site.main() automatically\n#import site\n"


def fake_embedded_python(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("python.exe", b"MZ python")
        archive.writestr("python311.dll", b"MZ dll")
        archive.writestr("python311.zip", b"stdlib")
        archive.writestr("python311._pth", DEFAULT_PTH)
    return path


def fake_model(directory: Path, name: str, content: bytes) -> Model:
    (directory / name).write_bytes(content)
    return Model(name, f"https://example.invalid/{name}", len(content), sha(content))


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


@pytest.fixture
def inputs(tmp_path: Path) -> ReleaseInputs:
    app = tmp_path / "repo" / "nkfi_attendance"
    (app / "static" / "app").mkdir(parents=True)
    (app / "face" / "models").mkdir(parents=True)
    (app / "__init__.py").write_text("")
    (app / "__main__.py").write_text("print('NKFI')")
    (app / "static" / "app" / "index.html").write_text("<title>NKFI Attendance</title>")
    (app / "__pycache__").mkdir()
    (app / "__pycache__" / "__main__.cpython-311.pyc").write_bytes(b"stale")
    models = app / "face" / "models"
    dlls = tmp_path / "system32"
    dlls.mkdir()
    for name in ("msvcp140.dll", "msvcp140_1.dll"):
        (dlls / name).write_bytes(b"MZ runtime")
    launcher = tmp_path / "repo" / "start_app.bat"
    launcher.write_text('"python\\python.exe" -m nkfi_attendance\r\n')
    licence = tmp_path / "repo" / "LICENSE"
    licence.write_text("MIT License")
    notices = tmp_path / "repo" / "assets" / "licences"
    notices.mkdir(parents=True)
    for name in ("YuNet-LICENSE.txt", "SFace-LICENSE.txt"):
        (notices / name).write_text("licence")
    return ReleaseInputs(
        embedded_python=fake_embedded_python(tmp_path / "python-embed.zip"),
        app_package=app,
        models_dir=models,
        models=(
            fake_model(models, "face_detection_yunet_2023mar.onnx", b"yunet"),
            fake_model(models, "face_recognition_sface_2021dec.onnx", b"sface"),
        ),
        runtime_dlls=(dlls / "msvcp140.dll", dlls / "msvcp140_1.dll"),
        launcher=launcher,
        licence=licence,
        notices=(notices / "YuNet-LICENSE.txt", notices / "SFace-LICENSE.txt"),
    )


def fake_pip(site_packages: Path) -> None:
    (site_packages / "fastapi").mkdir(parents=True)
    (site_packages / "fastapi" / "__init__.py").write_text("")


def files_in(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def test_a_release_holds_the_launcher_python_its_packages_the_app_and_both_models(
    inputs: ReleaseInputs, tmp_path: Path
):
    release = tmp_path / "release"

    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    assert {
        "start_app.bat",
        "README.txt",
        "LICENSE.txt",
        "python/python.exe",
        "python/python311.zip",
        "python/Lib/site-packages/fastapi/__init__.py",
        "python/Lib/site-packages/nkfi_attendance/__main__.py",
        "python/Lib/site-packages/nkfi_attendance/static/app/index.html",
        "python/Lib/site-packages/nkfi_attendance/face/models/face_detection_yunet_2023mar.onnx",
        "python/Lib/site-packages/nkfi_attendance/face/models/face_recognition_sface_2021dec.onnx",
    } <= files_in(release)


def test_the_release_carries_the_face_models_licences(inputs: ReleaseInputs, tmp_path: Path):
    """SFace is Apache-2.0, which asks for its licence to travel with the model."""
    release = tmp_path / "release"

    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    assert {"licences/YuNet-LICENSE.txt", "licences/SFace-LICENSE.txt"} <= files_in(release)


def test_the_bundled_python_finds_its_packages_only_inside_the_release(
    inputs: ReleaseInputs, tmp_path: Path
):
    release = tmp_path / "release"

    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    paths = (release / "python" / "python311._pth").read_text().splitlines()
    assert paths == ["python311.zip", ".", "Lib\\site-packages"]


def test_the_release_carries_the_cpp_runtime_onnxruntime_needs_beside_python(
    inputs: ReleaseInputs, tmp_path: Path
):
    """A clean Windows PC may lack the Visual C++ runtime, and the embedded Python brings
    only vcruntime140, so ONNX Runtime would fail to load without these."""
    release = tmp_path / "release"

    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    assert {"python/msvcp140.dll", "python/msvcp140_1.dll"} <= files_in(release)


def test_a_release_leaves_out_a_developer_copys_compiled_files(
    inputs: ReleaseInputs, tmp_path: Path
):
    release = tmp_path / "release"

    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    assert not [name for name in files_in(release) if name.endswith(".pyc")]


def test_the_readme_tells_the_hod_how_to_start_it_and_where_attendance_is_kept(
    inputs: ReleaseInputs, tmp_path: Path
):
    release = tmp_path / "release"

    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    readme = (release / "README.txt").read_text()
    assert readme.startswith("NKFI Attendance 0.1.0\n")
    assert "start_app.bat" in readme
    assert "data" in readme


def test_a_release_is_refused_when_a_face_model_is_missing(inputs: ReleaseInputs, tmp_path: Path):
    (inputs.models_dir / "face_recognition_sface_2021dec.onnx").unlink()

    with pytest.raises(ReleaseError, match="fetch_models.py"):
        assemble(inputs, tmp_path / "release", install_packages=fake_pip, version="0.1.0")


def test_a_release_is_refused_when_a_face_model_has_changed(inputs: ReleaseInputs, tmp_path: Path):
    (inputs.models_dir / "face_detection_yunet_2023mar.onnx").write_bytes(b"tamper")

    with pytest.raises(ReleaseError, match="fetch_models.py"):
        assemble(inputs, tmp_path / "release", install_packages=fake_pip, version="0.1.0")


def test_a_release_is_refused_until_the_screens_are_built(inputs: ReleaseInputs, tmp_path: Path):
    (inputs.app_package / "static" / "app" / "index.html").unlink()

    with pytest.raises(ReleaseError, match="npm run build"):
        assemble(inputs, tmp_path / "release", install_packages=fake_pip, version="0.1.0")


def test_a_release_is_refused_without_the_cpp_runtime(inputs: ReleaseInputs, tmp_path: Path):
    inputs.runtime_dlls[0].unlink()

    with pytest.raises(ReleaseError, match="Visual C\\+\\+"):
        assemble(inputs, tmp_path / "release", install_packages=fake_pip, version="0.1.0")


def test_the_release_zip_unpacks_into_one_folder_named_for_the_version(
    inputs: ReleaseInputs, tmp_path: Path
):
    release = tmp_path / "nkfi-attendance-0.1.0"
    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    zip_path = write_zip(release, tmp_path / "dist")

    assert zip_path.name == "nkfi-attendance-0.1.0-windows.zip"
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
    assert "nkfi-attendance-0.1.0/start_app.bat" in names
    assert all(name.startswith("nkfi-attendance-0.1.0/") for name in names)


PYTHON = b"embedded python"


def pinned() -> PinnedDownload:
    return PinnedDownload(
        "python-embed.zip", "https://example.invalid/python-embed.zip", sha(PYTHON)
    )


def test_the_embedded_python_is_downloaded_once_and_checked_against_its_pin(tmp_path: Path):
    downloads: list[str] = []

    def read_url(url: str) -> bytes:
        downloads.append(url)
        return PYTHON

    first = fetch_pinned(pinned(), tmp_path / "cache", read_url)
    second = fetch_pinned(pinned(), tmp_path / "cache", read_url)

    assert first == second
    assert first.read_bytes() == PYTHON
    assert downloads == ["https://example.invalid/python-embed.zip"]


def test_an_embedded_python_download_that_doesnt_match_its_pin_is_refused(tmp_path: Path):
    with pytest.raises(ReleaseError, match="sha256"):
        fetch_pinned(pinned(), tmp_path / "cache", lambda url: b"something else")

    assert not list((tmp_path / "cache").iterdir())


def test_the_zip_names_every_file_once(inputs: ReleaseInputs, tmp_path: Path):
    release = tmp_path / "nkfi-attendance-0.1.0"
    assemble(inputs, release, install_packages=fake_pip, version="0.1.0")

    data = write_zip(release, tmp_path / "dist").read_bytes()

    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert len(names) == len(set(names))


def test_start_app_runs_the_bundled_python_before_looking_for_a_developer_copy():
    """Unzipped and double-clicked, start_app.bat must start the release's own Python: the
    Central PC has none of its own, and the HOD types nothing in a terminal."""
    launcher = (Path(__file__).parents[2] / "start_app.bat").read_text().lower()

    bundled = launcher.index('"python\\python.exe" -m nkfi_attendance')
    developer = launcher.index('".venv\\scripts\\python.exe" -m nkfi_attendance')
    assert launcher.index('cd /d "%~dp0"') < bundled < developer
