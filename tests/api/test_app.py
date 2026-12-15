"""The app itself: serving the built UI."""

from __future__ import annotations

from fastapi.testclient import TestClient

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
