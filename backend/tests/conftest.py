"""Test setup: a throwaway database (and, when Ganache is running, a throwaway
contract), so the demo data is never touched.

Run from the backend folder:  python -m pytest
"""
import os
import pathlib
import sys
import tempfile

import pytest

TMP = pathlib.Path(tempfile.mkdtemp(prefix="certiguard_test_"))
os.environ["CERTIGUARD_DATABASE_URL"] = f"sqlite:///{(TMP / 'test.db').as_posix()}"
os.environ["CERTIGUARD_DEMO_PASSWORD"] = "test-pass-123"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app import config  # noqa: E402
from app.main import app  # noqa: E402
from app.security import limiter  # noqa: E402

PASSWORD = "test-pass-123"


@pytest.fixture(scope="session")
def chain():
    """A throwaway contract on Ganache, or skip the test if Ganache isn't running."""
    from app.services import blockchain
    try:
        address, _ = blockchain.deploy_contract()
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"Ganache not reachable: {e}")
    config.CONTRACT_ADDRESS = address
    return address


@pytest.fixture(scope="session")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        from sqlmodel import Session
        from app.db.database import engine
        from scripts.seed_users import ensure_users
        with Session(engine) as s:
            ensure_users(s)
        yield c


@pytest.fixture(autouse=True)
def _fresh_limits():
    limiter.reset()
    yield
    limiter.reset()


def login(client, who):
    r = client.post("/api/auth/login", json={"email": f"{who}@certiguard.demo", "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
