from solver import geometry
from solver.domain_sizing import compute_domain
from solver.render import RunParams, build_context, render_case, render_to_string


def _geo(tmp_path):
    path = tmp_path / "box.stl"
    geometry.write_box_stl(path, 4.0, 2.0, 1.0)
    return geometry.STLGeometry.from_file(path)


def test_domain_sizing(tmp_path):
    g = _geo(tmp_path)
    bbox = g.bounding_box()
    domain = compute_domain(bbox)
    # 5x upstream + 15x downstream on a length-4 body -> +80 total length.
    assert domain.length == (4.0 + 5 * 4.0 + 15 * 4.0)
    assert domain.zmin == bbox.zmin  # ground at body base


def test_render_U_contains_inlet_velocity(tmp_path):
    g = _geo(tmp_path)
    params = RunParams(speed_kph=200.0, yaw_deg=0.0)
    text = render_to_string("0/U", params, g)
    # 200 km/h = 55.5556 m/s along +X, zero crosswind.
    assert "55.555556 0.000000 0.000000" in text
    assert "noSlip" in text
    assert "movingWallVelocity" in text


def test_render_U_yawed_has_crosswind(tmp_path):
    g = _geo(tmp_path)
    text = render_to_string("0/U", RunParams(speed_kph=100.0, yaw_deg=10.0), g)
    # cos/sin of 10 deg at 27.778 m/s
    assert "27.355" in text  # Ux ~ 27.3556
    assert "4.82" in text    # Uy ~ 4.8224


def test_render_transport_properties_nu(tmp_path):
    g = _geo(tmp_path)
    text = render_to_string("constant/transportProperties", RunParams(), g)
    assert "nu" in text
    assert "Newtonian" in text


def test_render_controldict_solver_selection(tmp_path):
    g = _geo(tmp_path)
    straight = render_to_string("system/controlDict", RunParams(), g)
    assert "application     simpleFoam;" in straight

    corner = render_to_string(
        "system/controlDict",
        RunParams(corner_radius_m=80.0, vehicle_speed_kph=150.0), g,
    )
    assert "MRFSimpleFoam" in corner


def test_render_mrf_omega(tmp_path):
    g = _geo(tmp_path)
    ctx = build_context(
        RunParams(corner_radius_m=100.0, vehicle_speed_kph=180.0), g
    )
    # omega = (180/3.6) / 100 = 0.5 rad/s
    assert abs(ctx["omega_mrf"] - 0.5) < 1e-6
    text = render_to_string(
        "constant/MRFProperties",
        RunParams(corner_radius_m=100.0, vehicle_speed_kph=180.0), g,
    )
    assert "rotatingZone" in text
    assert "0.5" in text


def test_render_full_case(tmp_path):
    g = _geo(tmp_path)
    case = render_case(RunParams(), g, tmp_path / "case")
    for rel in ["0/U", "0/p", "0/k", "0/omega", "0/nut",
                "system/blockMeshDict", "system/controlDict",
                "system/fvSchemes", "system/fvSolution",
                "constant/turbulenceProperties", "constant/transportProperties"]:
        assert (case / rel).exists(), f"missing {rel}"
        assert (case / rel).read_text().strip() != ""


def test_blockmesh_has_domain_bounds(tmp_path):
    g = _geo(tmp_path)
    text = render_to_string("system/blockMeshDict", RunParams(), g)
    assert "inlet" in text and "outlet" in text and "ground" in text
    assert "hex (0 1 2 3 4 5 6 7)" in text
