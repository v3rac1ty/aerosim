"""Physics helpers: unit conversions and boundary-condition value derivation.

All functions are pure and unit-tested. See AeroSim Pro spec, Appendix 14.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

KPH_TO_MS = 1.0 / 3.6
GRAVITY = 9.80665


def kph_to_ms(kph: float) -> float:
    return kph * KPH_TO_MS


def ms_to_kph(ms: float) -> float:
    return ms / KPH_TO_MS


def reynolds(rho: float, velocity_ms: float, length_m: float, mu: float) -> float:
    """Re = (rho * V * L) / mu."""
    if mu <= 0:
        raise ValueError("Dynamic viscosity must be positive")
    return (rho * velocity_ms * length_m) / mu


def kinematic_viscosity(mu: float, rho: float) -> float:
    """nu = mu / rho."""
    if rho <= 0:
        raise ValueError("Air density must be positive")
    return mu / rho


def lateral_acceleration(velocity_ms: float, radius_m: float) -> float:
    """a_y = V^2 / R (m/s^2)."""
    if radius_m <= 0:
        raise ValueError("Corner radius must be positive")
    return (velocity_ms * velocity_ms) / radius_m


def lateral_g(velocity_ms: float, radius_m: float) -> float:
    return lateral_acceleration(velocity_ms, radius_m) / GRAVITY


def yaw_rate(velocity_ms: float, radius_m: float) -> float:
    """psi_dot = V / R (rad/s) — MRF rotating-frame omega."""
    if radius_m <= 0:
        raise ValueError("Corner radius must be positive")
    return velocity_ms / radius_m


def inlet_velocity_vector(speed_ms: float, yaw_deg: float) -> tuple[float, float, float]:
    """Freestream vector for a given yaw.

    Yaw rotates the incoming flow about +Z. 0 deg = head-on along +X.
    The car points +X; a positive yaw introduces a +Y crosswind component.
    """
    yaw = math.radians(yaw_deg)
    return (speed_ms * math.cos(yaw), speed_ms * math.sin(yaw), 0.0)


def turbulent_kinetic_energy(speed_ms: float, intensity: float = 0.05) -> float:
    """k = 1.5 * (U * I)^2."""
    return 1.5 * (speed_ms * intensity) ** 2


def specific_dissipation_rate(k: float, length_scale_m: float, c_mu: float = 0.09) -> float:
    """omega = sqrt(k) / (C_mu^0.25 * L)."""
    if length_scale_m <= 0:
        raise ValueError("Turbulence length scale must be positive")
    return math.sqrt(max(k, 1e-12)) / (c_mu ** 0.25 * length_scale_m)


def dynamic_pressure(rho: float, velocity_ms: float) -> float:
    """q = 0.5 * rho * V^2."""
    return 0.5 * rho * velocity_ms * velocity_ms


def force_from_coefficient(coefficient: float, rho: float, velocity_ms: float,
                           ref_area: float) -> float:
    """F = Cx * 0.5 * rho * V^2 * A."""
    return coefficient * dynamic_pressure(rho, velocity_ms) * ref_area


@dataclass(frozen=True)
class FlowConditions:
    """Derived flow quantities for a run; the single source of truth that both
    the real and mock solver paths consume."""

    speed_ms: float
    yaw_deg: float
    air_density: float
    dynamic_viscosity: float
    ref_area: float
    ref_length: float
    turbulence_length: float

    @property
    def velocity_vector(self) -> tuple[float, float, float]:
        return inlet_velocity_vector(self.speed_ms, self.yaw_deg)

    @property
    def nu(self) -> float:
        return kinematic_viscosity(self.dynamic_viscosity, self.air_density)

    @property
    def reynolds(self) -> float:
        return reynolds(self.air_density, self.speed_ms, self.ref_length,
                        self.dynamic_viscosity)

    @property
    def k(self) -> float:
        return turbulent_kinetic_energy(self.speed_ms)

    @property
    def omega(self) -> float:
        return specific_dissipation_rate(self.k, self.turbulence_length)

    @property
    def q(self) -> float:
        return dynamic_pressure(self.air_density, self.speed_ms)
