import sys
from pathlib import Path

import pytest

# Make the repo root importable so `import solver` works from anywhere.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solver import geometry  # noqa: E402


@pytest.fixture
def sphere_stl(tmp_path):
    path = tmp_path / "sphere.stl"
    geometry.write_sphere_stl(path, radius=0.5, subdiv=3)
    return path


@pytest.fixture
def box_stl(tmp_path):
    path = tmp_path / "box.stl"
    geometry.write_box_stl(path, lx=4.0, ly=2.0, lz=1.0)
    return path
