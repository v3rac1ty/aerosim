"""Parse aerodynamic coefficients from a solver log.

Works for both real OpenFOAM `forceCoeffs` log output and the AeroSim mock
solver, which deliberately emits the same coefficient block format so a single
parser serves both paths.

Recognised tokens (last occurrence wins — i.e. the converged iteration):
    Cd, Cl, Cl(f), Cl(r), Cm, Cs
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from . import physics

# Match "Cd    = 0.872" / "Cd = 0.872" / "Cd:0.872", and parenthesised forms.
_NUM = r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?"
_PATTERNS = {
    "Cd": re.compile(rf"\bCd\b\s*[:=]\s*({_NUM})"),
    "Cl": re.compile(rf"\bCl\b\s*[:=]\s*({_NUM})"),
    "Cl_front": re.compile(rf"\bCl\(f\)\s*[:=]\s*({_NUM})"),
    "Cl_rear": re.compile(rf"\bCl\(r\)\s*[:=]\s*({_NUM})"),
    "Cm": re.compile(rf"\bCm\b\s*[:=]\s*({_NUM})"),
    "Cs": re.compile(rf"\bCs\b\s*[:=]\s*({_NUM})"),
}


@dataclass
class Coefficients:
    Cd: float
    Cl_total: float
    Cl_front: float
    Cl_rear: float
    Cm: float
    Cs: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


class CoefficientParseError(ValueError):
    pass


def parse_coefficients(log_text: str) -> Coefficients:
    """Extract the final coefficient set from a forceCoeffs-style log."""
    found: dict[str, float] = {}
    for key, pattern in _PATTERNS.items():
        matches = pattern.findall(log_text)
        if matches:
            found[key] = float(matches[-1])

    if "Cd" not in found:
        raise CoefficientParseError("No Cd value found in solver log")

    cl_total = found.get("Cl")
    cl_front = found.get("Cl_front")
    cl_rear = found.get("Cl_rear")

    # Reconcile total vs front/rear split if any are missing.
    if cl_total is None and cl_front is not None and cl_rear is not None:
        cl_total = cl_front + cl_rear
    if cl_total is None:
        cl_total = 0.0
    if cl_front is None or cl_rear is None:
        cl_front = cl_total / 2.0
        cl_rear = cl_total / 2.0

    return Coefficients(
        Cd=found["Cd"],
        Cl_total=cl_total,
        Cl_front=cl_front,
        Cl_rear=cl_rear,
        Cm=found.get("Cm", 0.0),
        Cs=found.get("Cs", 0.0),
    )


def build_results(coeffs: Coefficients, *, air_density: float, speed_ms: float,
                  ref_area: float) -> dict:
    """Assemble the full results payload (forces + balance) from coefficients.

    Mirrors the sample JSON in spec section 07.
    """
    drag_n = physics.force_from_coefficient(coeffs.Cd, air_density, speed_ms, ref_area)
    # Downforce is positive when Cl is negative (lift down).
    downforce_n = -physics.force_from_coefficient(
        coeffs.Cl_total, air_density, speed_ms, ref_area
    )

    front_mag = abs(coeffs.Cl_front)
    rear_mag = abs(coeffs.Cl_rear)
    total_mag = front_mag + rear_mag
    if total_mag > 0:
        front_pct = round(100.0 * front_mag / total_mag, 1)
        rear_pct = round(100.0 * rear_mag / total_mag, 1)
    else:
        front_pct = rear_pct = 50.0

    return {
        "coefficients": {
            "Cd": round(coeffs.Cd, 4),
            "Cl_total": round(coeffs.Cl_total, 4),
            "Cl_front": round(coeffs.Cl_front, 4),
            "Cl_rear": round(coeffs.Cl_rear, 4),
            "Cs": round(coeffs.Cs, 4),
            "Cm": round(coeffs.Cm, 4),
        },
        "forces_N": {
            "drag": round(drag_n, 1),
            "downforce": round(downforce_n, 1),
        },
        "balance_pct": {"front": front_pct, "rear": rear_pct},
    }
