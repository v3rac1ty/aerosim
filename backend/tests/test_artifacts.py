import json

from app.services import artifacts
from solver.geometry import STLGeometry, write_box_stl

_RESULTS = {
    "coefficients": {"Cd": 0.47, "Cl_total": -2.0, "Cl_front": -0.9,
                     "Cl_rear": -1.1, "Cs": 0.04, "Cm": -0.02},
    "forces_N": {"drag": 1234.0, "downforce": 5678.0},
    "balance_pct": {"front": 45.0, "rear": 55.0},
}


def test_csv_has_header_and_row():
    lines = artifacts.results_to_csv(_RESULTS).strip().splitlines()
    assert lines[0].startswith("Cd,Cl_total")
    assert "0.47" in lines[1]


def test_json_includes_run_id():
    payload = json.loads(artifacts.results_to_json(_RESULTS, "run_x", "car.stl"))
    assert payload["run_id"] == "run_x"
    assert payload["geometry"] == "car.stl"
    assert payload["coefficients"]["Cd"] == 0.47


def test_vtk_is_valid_polydata(tmp_path):
    path = tmp_path / "b.stl"
    write_box_stl(path, 2.0, 1.0, 1.0)
    geom = STLGeometry.from_file(path)
    vtk = artifacts.geometry_to_vtk(geom, _RESULTS)
    assert vtk.startswith("# vtk DataFile Version")
    assert "DATASET POLYDATA" in vtk
    assert "SCALARS Cp float" in vtk


def test_png_has_valid_signature(tmp_path):
    out = artifacts.write_pressure_png(tmp_path / "p.png", width=32, height=8)
    data = out.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert b"IHDR" in data[:32]
    assert data[-8:] == b"IEND\xaeB`\x82"
