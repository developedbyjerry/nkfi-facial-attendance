from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from nkfi_attendance.app import create_app
from nkfi_attendance.deps import get_clock, get_face_engine
from tests.fakes import FakeClock, FakeFaceEngine


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def face_engine() -> FakeFaceEngine:
    return FakeFaceEngine()


@pytest.fixture
def client(tmp_path, clock, face_engine) -> TestClient:
    app = create_app(data_dir=tmp_path)
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_face_engine] = lambda: face_engine
    with TestClient(app) as c:
        yield c


@pytest.fixture
def central_pc(client) -> TestClient:
    """A client whose machine has finished first-run setup as the Central PC."""
    assert client.post("/api/setup", json={"role": "central_pc"}).status_code == 201
    return client


def login(client: TestClient, department: str, pin: str) -> dict[str, str]:
    r = client.post("/api/sessions", json={"department": department, "pin": pin})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
