"""The app itself: serving the built UI."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import nkfi_attendance
from nkfi_attendance.app import create_app
from tests.conftest import TEST_SCRYPT_COST


def test_the_page_is_checked_on_every_visit_so_an_upgrade_shows_at_once(tmp_path):
    """index.html names the bundle of the day, so a browser must never reuse an old copy of
    it; the bundles themselves are named by their content and never change."""
    ui = tmp_path / "ui"
    (ui / "assets").mkdir(parents=True)
    (ui / "index.html").write_text('<script src="/assets/index-abc123.js"></script>')
    (ui / "assets" / "index-abc123.js").write_text("console.log('NKFI')")
    app = create_app(
        tmp_path / "data", scrypt_cost=TEST_SCRYPT_COST, durable_writes=False, ui_dir=ui
    )

    with TestClient(app) as client:
        page = client.get("/")
        bundle = client.get("/assets/index-abc123.js")

    assert (page.status_code, page.headers["cache-control"]) == (200, "no-cache")
    assert bundle.headers["cache-control"] == "public, max-age=31536000, immutable"


NETWORK_MODULES = {"urllib.request", "http.client", "ftplib", "smtplib", "httpx", "requests"}


def test_the_app_downloads_nothing_at_runtime():
    """Everything the app uses ships inside the release (#18). The opt-in Off-site Copy is
    the one module allowed to reach the internet, and it only uploads (ADR-0008)."""
    package = Path(nkfi_attendance.__file__).parent
    reaching_out = set()
    for source in package.rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = {node.module} | {f"{node.module}.{a.name}" for a in node.names}
            else:
                continue
            if names & NETWORK_MODULES:
                reaching_out.add(source.relative_to(package).as_posix())

    assert reaching_out == {"backup/offsite.py"}


def test_the_screens_load_nothing_from_the_internet():
    """No CDN, web font or analytics: the built page names only files served by the app."""
    page = Path(nkfi_attendance.__file__).parent / "static" / "app" / "index.html"
    if not page.is_file():
        pytest.skip("the UI isn't built: run npm run build in ui")
    assert not re.findall(r"""(?:src|href)=["']?(?:https?:)?//""", page.read_text(encoding="utf-8"))
