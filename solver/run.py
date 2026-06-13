"""End-to-end solve orchestration.

Chooses a solver backend (real OpenFOAM when available, otherwise the mock),
renders the case, runs the solve while streaming log lines to an optional
callback, post-processes the coefficients, and returns the full results payload.
"""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Callable

from . import mock_solver, postprocess
from .geometry import STLGeometry
from .physics import kph_to_ms
from .render import RunParams, build_context, render_case

LogCallback = Callable[[str], None]


def detect_backend(preference: str | None = None) -> str:
    """Return 'openfoam' or 'mock'.

    preference: 'auto' (default), 'openfoam', or 'mock'. With 'auto' (or None)
    the real solver is used only if simpleFoam is on PATH.
    """
    pref = (preference or os.getenv("SOLVER_BACKEND", "auto")).lower()
    if pref == "mock":
        return "mock"
    has_openfoam = shutil.which("simpleFoam") is not None
    if pref == "openfoam":
        if not has_openfoam:
            raise RuntimeError("SOLVER_BACKEND=openfoam but simpleFoam not on PATH")
        return "openfoam"
    return "openfoam" if has_openfoam else "mock"


def solve(params: RunParams, stl_path: str | Path, workdir: str | Path,
          on_log: LogCallback | None = None,
          backend: str | None = None) -> dict:
    """Run a full solve and return the results payload (spec section 07)."""
    geometry = STLGeometry.from_file(stl_path)
    chosen = detect_backend(backend)
    workdir = Path(workdir)
    case_dir = workdir / "case"
    case_dir.mkdir(parents=True, exist_ok=True)

    # Always render the OpenFOAM case (real solver consumes it; mock keeps it
    # as an audit artefact and proof the templates render for these params).
    render_case(params, geometry, case_dir)
    _copy_stl_into_case(stl_path, case_dir)

    start = time.perf_counter()
    if chosen == "openfoam":
        log_text = _run_openfoam(case_dir, on_log)
    else:
        log_text = _run_mock(geometry, params, case_dir, on_log)
    elapsed = time.perf_counter() - start

    coeffs = postprocess.parse_coefficients(log_text)
    speed_ms = kph_to_ms(params.speed_kph)
    context = build_context(params, geometry)
    ref_area = context["ref_area"]

    results = postprocess.build_results(
        coeffs, air_density=params.air_density, speed_ms=speed_ms, ref_area=ref_area,
    )
    results["conditions"] = {
        "speed_kph": params.speed_kph,
        "yaw_deg": params.yaw_deg,
        "rideheight_f_mm": params.ride_height_front_mm,
        "rideheight_r_mm": params.ride_height_rear_mm,
        "air_density": params.air_density,
        "cornering": params.cornering,
        "corner_radius_m": params.corner_radius_m,
    }
    results["reference"] = {
        "ref_area_m2": round(ref_area, 5),
        "wheelbase_m": params.wheelbase,
        "reynolds": round(context["reynolds"], 1),
    }
    results["solver"] = {
        "backend": chosen,
        "iterations": params.max_iterations,
        "residual_p": _final_residual(log_text),
        "elapsed_s": round(elapsed, 3),
    }
    return results


def _run_mock(geometry: STLGeometry, params: RunParams, case_dir: Path,
              on_log: LogCallback | None) -> str:
    lines: list[str] = []
    for line in mock_solver.iter_residual_log(geometry, params):
        lines.append(line)
        if on_log is not None:
            on_log(line)
    text = "\n".join(lines) + "\n"
    (case_dir / "log.simpleFoam").write_text(text, encoding="utf-8")
    return text


def _run_openfoam(case_dir: Path, on_log: LogCallback | None) -> str:  # pragma: no cover
    """Run the real OpenFOAM toolchain. Exercised only where OpenFOAM exists."""
    import subprocess

    log_lines: list[str] = []
    steps = [
        ["surfaceFeatureExtract"],
        ["blockMesh"],
        ["snappyHexMesh", "-overwrite"],
        ["simpleFoam"],
    ]
    for cmd in steps:
        if shutil.which(cmd[0]) is None:
            continue
        proc = subprocess.Popen(
            cmd, cwd=str(case_dir), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\n")
            log_lines.append(line)
            if on_log is not None:
                on_log(line)
        proc.wait()
    text = "\n".join(log_lines) + "\n"
    (case_dir / "log.simpleFoam").write_text(text, encoding="utf-8")
    return text


def _copy_stl_into_case(stl_path: str | Path, case_dir: Path) -> None:
    dest_dir = case_dir / "constant" / "triSurface"
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(stl_path, dest_dir / "car.stl")


def _final_residual(log_text: str) -> float:
    import re
    matches = re.findall(
        r"Solving for p, Initial residual = ([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)",
        log_text,
    )
    return float(matches[-1]) if matches else 0.0
