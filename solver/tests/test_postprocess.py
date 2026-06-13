"""Coefficient extraction from a known OpenFOAM forceCoeffs log fixture."""

from solver import postprocess

# Trimmed but representative simpleFoam + forceCoeffs log tail. The parser must
# pick the FINAL (converged) block, not the earlier ramping one.
KNOWN_LOG = """
Time = 799
forceCoeffs forceCoeffs write:
    Cm    = -0.010000
    Cd    = 0.400000
    Cl    = -2.000000
    Cl(f) = -0.900000
    Cl(r) = -1.100000
    Cs    = 0.020000

Time = 800
smoothSolver:  Solving for Ux, Initial residual = 9.1e-06, Final residual = 1e-08, No Iterations 2
GAMG:  Solving for p, Initial residual = 1.2e-05, Final residual = 9e-08, No Iterations 4
forceCoeffs forceCoeffs write:
    Cm    = -0.018000
    Cd    = 0.872000
    Cl    = -3.241000
    Cl(f) = -1.489000
    Cl(r) = -1.752000
    Cs    = 0.043000
SIMPLE solution converged in 800 iterations
End
"""


def test_parse_known_log_final_block():
    c = postprocess.parse_coefficients(KNOWN_LOG)
    assert abs(c.Cd - 0.872) < 1e-9
    assert abs(c.Cl_total - (-3.241)) < 1e-9
    assert abs(c.Cl_front - (-1.489)) < 1e-9
    assert abs(c.Cl_rear - (-1.752)) < 1e-9
    assert abs(c.Cm - (-0.018)) < 1e-9
    assert abs(c.Cs - 0.043) < 1e-9


def test_build_results_matches_spec_shape():
    c = postprocess.parse_coefficients(KNOWN_LOG)
    results = postprocess.build_results(
        c, air_density=1.225, speed_ms=55.5556, ref_area=1.5,
    )
    assert results["coefficients"]["Cd"] == 0.872
    assert results["forces_N"]["drag"] > 0
    # Negative Cl -> positive downforce.
    assert results["forces_N"]["downforce"] > 0
    bal = results["balance_pct"]
    assert abs(bal["front"] + bal["rear"] - 100.0) < 0.2
    # Cl(f)=-1.489, Cl(r)=-1.752 -> rear-biased.
    assert bal["rear"] > bal["front"]


def test_missing_split_reconciles():
    log = "Cd = 0.30\nCl = -1.0\n"
    c = postprocess.parse_coefficients(log)
    assert abs(c.Cl_front - (-0.5)) < 1e-9
    assert abs(c.Cl_rear - (-0.5)) < 1e-9


def test_no_cd_raises():
    import pytest
    with pytest.raises(postprocess.CoefficientParseError):
        postprocess.parse_coefficients("no coefficients here")
