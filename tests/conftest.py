from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nkfi_attendance.app import create_app
from nkfi_attendance.deps import get_clock, get_face_engine
from nkfi_attendance.devices.keystore import PlainKeyStore
from nkfi_attendance.face.liveness import LivenessRules
from nkfi_attendance.face.matcher import MatchRules
from tests.fakes import FakeClock, FakeFaceEngine, FakeOffsite

TEST_SCRYPT_COST = 2**4


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def face_engine() -> FakeFaceEngine:
    return FakeFaceEngine()


@pytest.fixture
def offsite() -> FakeOffsite:
    return FakeOffsite()


def machine(
    data_dir: Path,
    clock: FakeClock,
    face_engine: FakeFaceEngine,
    liveness_rules: LivenessRules | None = None,
    match_rules: MatchRules | None = None,
    sheet_fonts: Path | None = None,
    offsite: FakeOffsite | None = None,
) -> TestClient:
    """One machine's app, sharing the test's clock and Face Engine. Cheap PIN hashing, no
    waiting for the disk and no font embedded in PDFs keep the suite fast; test_access covers
    the production settings, test_devices covers Windows DPAPI, and test_reports the font.
    The backup timer doesn't run on its own: test_backup calls its check() on the fake clock,
    and an Off-site Copy uploads before the request returns."""
    app = create_app(
        data_dir=data_dir,
        clock=clock,
        scrypt_cost=TEST_SCRYPT_COST,
        durable_writes=False,
        key_store=PlainKeyStore(),
        liveness_rules=liveness_rules,
        match_rules=match_rules,
        sheet_fonts=sheet_fonts,
        backup_check_seconds=None,
        offsite=offsite or FakeOffsite(),
        offsite_in_background=False,
    )
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_face_engine] = lambda: face_engine
    return TestClient(app)


@pytest.fixture
def client(tmp_path, clock, face_engine, offsite) -> Iterator[TestClient]:
    with machine(tmp_path, clock, face_engine, offsite=offsite) as c:
        yield c


@pytest.fixture
def capture_device(tmp_path, clock, face_engine) -> Iterator[TestClient]:
    """A second machine in the same process: a Lecturer's laptop set up as a Capture Device."""
    with machine(tmp_path / "capture-device", clock, face_engine) as c:
        assert c.post("/api/setup", json={"role": "capture_device"}).status_code == 201
        yield c


@pytest.fixture
def central_pc(client) -> TestClient:
    """A client whose machine has finished first-run setup as the Central PC."""
    assert client.post("/api/setup", json={"role": "central_pc"}).status_code == 201
    return client


def login(client: TestClient, department: str, pin: str) -> dict[str, str]:
    r = client.post("/api/logins", json={"department": department, "pin": pin})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def hod(central_pc: TestClient) -> dict[str, str]:
    """Auth headers for Computer Science's HOD, logged in."""
    central_pc.put("/api/departments/CS/pin", json={"pin": "4821"})
    return login(central_pc, "CS", "4821")


def hod_of(client: TestClient, department: str) -> dict[str, str]:
    """Set `department`'s HOD PIN and log its HOD in."""
    client.put(f"/api/departments/{department}/pin", json={"pin": "9034"})
    return login(client, department, "9034")
