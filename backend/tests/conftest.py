import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Configure a fully self-contained environment BEFORE importing the app.
_TMP = Path(tempfile.mkdtemp(prefix="aerosim_test_"))
os.environ.update(
    APP_ENV="test",
    SOLVER_BACKEND="mock",
    AUTH_REQUIRED="false",
    REDIS_URL="",
    S3_ENDPOINT="",
    SOLVER_WORKDIR=str(_TMP),
    DATABASE_URL=f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    SOLVER_MAX_ITERATIONS="120",
)

from solver import geometry  # noqa: E402


@pytest.fixture(scope="session")
def sphere_bytes() -> bytes:
    path = _TMP / "sphere_fixture.stl"
    geometry.write_sphere_stl(path, radius=0.5, subdiv=3)
    return path.read_bytes()


@pytest.fixture(scope="session")
def box_bytes() -> bytes:
    path = _TMP / "box_fixture.stl"
    geometry.write_box_stl(path, 4.0, 2.0, 1.0)
    return path.read_bytes()


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c
