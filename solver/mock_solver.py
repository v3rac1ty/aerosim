"""Physics-flavoured mock solver.

Used when a real OpenFOAM installation is unavailable. It produces a
deterministic, geometry-aware set of coefficients and a streaming residual log
in the SAME forceCoeffs format the real solver emits, so the rest of the stack
(WebSocket streaming, postprocess, results JSON) is exercised end-to-end.

Calibration target: a unit sphere returns Cd ~= 0.47 (textbook value), which is
what the Phase-4 integration test asserts.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from .geometry import STLGeometry
from .physics import kph_to_ms
from .postprocess import Coefficients
from .render import RunParams

# Sphere volume fill = (4/3 pi r^3) / (2r)^3 = pi/6.
_SPHERE_FILL = math.pi / 6.0
_CD_SPHERE = 0.47
_CD_BOX = 1.05


def mock_coefficients(geometry: STLGeometry, params: RunParams) -> Coefficients:
    """Deterministic coefficients derived from geometry + run params."""
    bbox = geometry.bounding_box()
    bbox_vol = max(bbox.volume, 1e-12)
    fill = min(max(geometry.signed_volume() / bbox_vol, 0.05), 1.0)

    # Drag: interpolate between sphere (fill=pi/6) and box (fill=1).
    slope = (_CD_BOX - _CD_SPHERE) / (1.0 - _SPHERE_FILL)
    cd = _CD_SPHERE + (fill - _SPHERE_FILL) * slope
    cd = _clamp(cd, 0.15, 1.30)

    # Lift: ground-effect downforce scales with slenderness (length/height).
    # A sphere/cube (slenderness ~ 1) is ~symmetric -> ~0 lift.
    slenderness = bbox.length / max(bbox.height, 1e-6)
    base_cl = -0.6 * (slenderness - 1.0)
    yaw_rad = math.radians(params.yaw_deg)
    cl_total = base_cl * (1.0 - 0.10 * math.sin(yaw_rad) ** 2)
    cl_total = _clamp(cl_total, -4.0, 0.5)

    # Front/rear split from rake (rear higher -> more front downforce).
    rake = params.ride_height_rear_mm - params.ride_height_front_mm
    front_share = _clamp(0.46 + 0.002 * rake, 0.40, 0.55)
    cl_front = cl_total * front_share
    cl_rear = cl_total * (1.0 - front_share)

    # Side force from yaw; pitch moment from balance offset.
    cs = 0.5 * math.sin(yaw_rad)
    cm = (front_share - 0.5) * 0.4

    return Coefficients(
        Cd=cd, Cl_total=cl_total, Cl_front=cl_front,
        Cl_rear=cl_rear, Cm=cm, Cs=cs,
    )


def iter_residual_log(geometry: STLGeometry, params: RunParams,
                      log_points: int = 80) -> Iterator[str]:
    """Yield solver-log lines line-by-line, converging to the final values.

    Suitable for streaming over a WebSocket. The final iteration block contains
    the converged coefficients parsed by postprocess.parse_coefficients.
    """
    final = mock_coefficients(geometry, params)
    iterations = max(params.max_iterations, 1)
    log_points = min(log_points, iterations)
    yield "/*-- AeroSim Pro mock solver (no OpenFOAM detected) --*/"
    yield "Create mesh for time = 0"
    yield "Starting time loop"
    yield ""

    for p in range(1, log_points + 1):
        it = round(iterations * p / log_points)
        frac = p / log_points
        # Residuals decay geometrically with a small noise-free floor.
        decay = 0.92 ** p
        r_ux = max(8.0e-1 * decay, 1e-6)
        r_uy = max(7.0e-1 * decay, 1e-6)
        r_uz = max(6.0e-1 * decay, 1e-6)
        r_p = max(9.0e-1 * decay, 1e-6)
        r_k = max(5.0e-1 * decay, 1e-6)
        r_w = max(5.0e-1 * decay, 1e-6)
        # Coefficients ramp in with an ease-out toward the converged value.
        ramp = 1.0 - (1.0 - frac) ** 2

        yield f"Time = {it}"
        yield (f"smoothSolver:  Solving for Ux, Initial residual = {r_ux:.6e}, "
               f"Final residual = {r_ux*1e-2:.6e}, No Iterations 3")
        yield (f"smoothSolver:  Solving for Uy, Initial residual = {r_uy:.6e}, "
               f"Final residual = {r_uy*1e-2:.6e}, No Iterations 3")
        yield (f"smoothSolver:  Solving for Uz, Initial residual = {r_uz:.6e}, "
               f"Final residual = {r_uz*1e-2:.6e}, No Iterations 3")
        yield (f"GAMG:  Solving for p, Initial residual = {r_p:.6e}, "
               f"Final residual = {r_p*1e-2:.6e}, No Iterations 5")
        yield (f"smoothSolver:  Solving for k, Initial residual = {r_k:.6e}, "
               f"Final residual = {r_k*1e-2:.6e}, No Iterations 2")
        yield (f"smoothSolver:  Solving for omega, Initial residual = {r_w:.6e}, "
               f"Final residual = {r_w*1e-2:.6e}, No Iterations 2")
        yield from _coeff_block(final, ramp)
        yield f"ExecutionTime = {it * 0.45:.2f} s  ClockTime = {it * 0.46:.0f} s"
        yield ""

    yield "SIMPLE solution converged in {} iterations".format(iterations)
    yield "End"


def _coeff_block(final: Coefficients, ramp: float) -> Iterator[str]:
    yield "forceCoeffs forceCoeffs write:"
    yield f"    Cm    = {final.Cm * ramp:.6f}"
    yield f"    Cd    = {final.Cd * ramp:.6f}"
    yield f"    Cl    = {final.Cl_total * ramp:.6f}"
    yield f"    Cl(f) = {final.Cl_front * ramp:.6f}"
    yield f"    Cl(r) = {final.Cl_rear * ramp:.6f}"
    yield f"    Cs    = {final.Cs * ramp:.6f}"


def render_log(geometry: STLGeometry, params: RunParams) -> str:
    """Full mock log as a single string."""
    return "\n".join(iter_residual_log(geometry, params)) + "\n"


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def speed_ms_of(params: RunParams) -> float:
    return kph_to_ms(params.speed_kph)
