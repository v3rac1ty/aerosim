import math

import pytest

from solver import physics


def test_kph_ms_roundtrip():
    assert math.isclose(physics.kph_to_ms(200.0), 55.5556, rel_tol=1e-4)
    assert math.isclose(physics.ms_to_kph(physics.kph_to_ms(123.0)), 123.0)


def test_reynolds():
    re = physics.reynolds(1.225, 55.556, 3.6, 1.789e-5)
    assert math.isclose(re, 1.369e7, rel_tol=1e-2)


def test_kinematic_viscosity():
    nu = physics.kinematic_viscosity(1.789e-5, 1.225)
    assert math.isclose(nu, 1.4604e-5, rel_tol=1e-3)


def test_lateral_g():
    # 250 km/h = 69.44 m/s around 100 m -> ~4.9 g
    g = physics.lateral_g(physics.kph_to_ms(250.0), 100.0)
    assert 4.8 < g < 5.0


def test_yaw_rate():
    assert math.isclose(physics.yaw_rate(50.0, 100.0), 0.5)


def test_inlet_vector_headon():
    ux, uy, uz = physics.inlet_velocity_vector(50.0, 0.0)
    assert math.isclose(ux, 50.0)
    assert math.isclose(uy, 0.0, abs_tol=1e-9)
    assert uz == 0.0


def test_inlet_vector_yawed():
    ux, uy, _ = physics.inlet_velocity_vector(100.0, 10.0)
    assert math.isclose(ux, 100.0 * math.cos(math.radians(10)))
    assert math.isclose(uy, 100.0 * math.sin(math.radians(10)))


def test_invalid_inputs():
    with pytest.raises(ValueError):
        physics.reynolds(1.2, 10, 1, 0)
    with pytest.raises(ValueError):
        physics.lateral_acceleration(10, 0)
    with pytest.raises(ValueError):
        physics.kinematic_viscosity(1e-5, 0)


def test_flow_conditions_derived():
    fc = physics.FlowConditions(
        speed_ms=55.556, yaw_deg=0.0, air_density=1.225,
        dynamic_viscosity=1.789e-5, ref_area=1.5, ref_length=3.6,
        turbulence_length=0.1,
    )
    assert fc.k > 0
    assert fc.omega > 0
    assert fc.nu > 0
    assert fc.q > 0
