"""Start the app on localhost and open it in the default browser.

python -m nkfi_attendance [--data-dir DIR] [--port PORT] [--no-browser]
"""

from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

import uvicorn

from nkfi_attendance.app import create_app
from nkfi_attendance.face.engine import FaceEngine, NoFaceEngine
from nkfi_attendance.face.yunet_sface import YuNetSFace, models_present

HOST = "127.0.0.1"  # localhost only: nothing on the network can reach the app


def face_engine() -> FaceEngine:
    if models_present():
        return YuNetSFace()
    print("Face models are missing, so Face Enrollment can't find faces.")
    print("Developers: run  python scripts/fetch_models.py")
    return NoFaceEngine()


def main() -> None:
    parser = argparse.ArgumentParser(prog="nkfi_attendance")
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"), help="where the database lives"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    app = create_app(data_dir=args.data_dir.resolve(), face_engine=face_engine())
    url = f"http://{HOST}:{args.port}/"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    print(f"NKFI Attendance is running at {url}  (close this window to stop it)")
    uvicorn.run(app, host=HOST, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
