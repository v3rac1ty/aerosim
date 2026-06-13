"""Mock solver + full solve orchestration, including the sphere Cd ~ 0.47 check."""

from solver import mock_solver, postprocess, run
from solver.geometry import STLGeometry
from solver.render import RunParams


def test_mock_sphere_cd_near_textbook(sphere_stl):
    g = STLGeometry.from_file(sphere_stl)
    c = mock_solver.mock_coefficients(g, RunParams(speed_kph=200.0))
    # Textbook sphere drag coefficient ~ 0.47.
    assert 0.42 < c.Cd < 0.52
    # A symmetric sphere should make little lift.
    assert abs(c.Cl_total) < 0.6


def test_mock_box_higher_drag(box_stl):
    g = STLGeometry.from_file(box_stl)
    c = mock_solver.mock_coefficients(g, RunParams())
    # A slender box (4x2x1) generates downforce via ground effect.
    assert c.Cl_total < 0


def test_mock_yaw_makes_side_force(box_stl):
    g = STLGeometry.from_file(box_stl)
    straight = mock_solver.mock_coefficients(g, RunParams(yaw_deg=0.0))
    yawed = mock_solver.mock_coefficients(g, RunParams(yaw_deg=10.0))
    assert abs(straight.Cs) < 1e-6
    assert yawed.Cs > 0


def test_mock_log_is_parseable(sphere_stl):
    g = STLGeometry.from_file(sphere_stl)
    log = mock_solver.render_log(g, RunParams())
    c = postprocess.parse_coefficients(log)
    final = mock_solver.mock_coefficients(g, RunParams())
    assert abs(c.Cd - final.Cd) < 1e-3


def test_full_solve_sphere(tmp_path, sphere_stl):
    streamed = []
    results = run.solve(
        RunParams(speed_kph=200.0, yaw_deg=0.0),
        sphere_stl, tmp_path / "work",
        on_log=streamed.append, backend="mock",
    )
    assert results["solver"]["backend"] == "mock"
    assert 0.42 < results["coefficients"]["Cd"] < 0.52
    assert results["solver"]["elapsed_s"] >= 0
    assert len(streamed) > 10  # log streamed line-by-line
    # Case rendered as an audit artefact.
    assert (tmp_path / "work" / "case" / "system" / "controlDict").exists()
    assert (tmp_path / "work" / "case" / "constant" / "triSurface" / "car.stl").exists()


def test_detect_backend_mock_forced(monkeypatch):
    monkeypatch.setenv("SOLVER_BACKEND", "mock")
    assert run.detect_backend() == "mock"
