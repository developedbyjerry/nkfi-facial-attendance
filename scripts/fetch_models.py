"""Download the YuNet and SFace face models (ADR-0002) into nkfi_attendance/face/models/.

A developer script: the app itself never downloads anything. Each file is checked against
the size and sha256 pinned here, so a changed or corrupted download is refused.

    python scripts/fetch_models.py
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent.parent / "nkfi_attendance" / "face" / "models"
ZOO = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"


@dataclass(frozen=True)
class Model:
    name: str
    url: str
    size: int
    sha256: str


MODELS = [
    Model(
        "face_detection_yunet_2023mar.onnx",  # MIT licence
        f"{ZOO}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        232_589,
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    Model(
        "face_recognition_sface_2021dec.onnx",  # Apache-2.0 licence
        f"{ZOO}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        38_696_353,
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
]


def is_valid(path: Path, model: Model) -> bool:
    if not path.is_file() or path.stat().st_size != model.size:
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == model.sha256


def fetch(model: Model) -> None:
    target = MODELS_DIR / model.name
    if is_valid(target, model):
        print(f"{model.name}: already here")
        return
    partial = target.with_suffix(".part")
    print(f"{model.name}: downloading {model.size / 1e6:.1f} MB")
    with urllib.request.urlopen(model.url, timeout=120) as response:  # noqa: S310 - pinned https URL
        partial.write_bytes(response.read())
    if not is_valid(partial, model):
        partial.unlink()
        sys.exit(f"{model.name}: the download doesn't match its pinned sha256. Nothing was kept")
    partial.replace(target)
    print(f"{model.name}: checked and saved")


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for model in MODELS:
        fetch(model)


if __name__ == "__main__":
    main()
