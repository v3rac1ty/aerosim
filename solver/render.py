"""Render the full OpenFOAM case directory from Jinja2 templates.

Builds a single template context from the run parameters + derived physics +
auto-sized domain, then renders every template file under templates/ into an
output case directory, preserving structure.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from . import physics
from .domain_sizing import block_mesh_cells, compute_domain
from .geometry import STLGeometry

TEMPLATES_DIR = Path(__file__).parent / "templates"

# Files (relative to templates/) that make up a case.
CASE_FILES = [
    "0/U", "0/p", "0/k", "0/omega", "0/nut",
    "constant/turbulenceProperties", "constant/transportProperties",
    "constant/MRFProperties",
    "system/blockMeshDict", "system/snappyHexMeshDict",
    "system/controlDict", "system/fvSchemes", "system/fvSolution",
]


@dataclass
class RunParams:
    """Validated, normalised input for a single run."""

    speed_kph: float = 200.0
    yaw_deg: float = 0.0
    corner_radius_m: float | None = None
    vehicle_speed_kph: float | None = None
    ride_height_front_mm: float = 30.0
    ride_height_rear_mm: float = 40.0
    air_density: float = 1.225
    dynamic_viscosity: float = 1.789e-5
    ref_area: float | None = None          # None -> auto from plan area
    wheelbase: float = 3.6
    max_iterations: int = 800
    turbulence_intensity: float = 0.05
    refinement_min: int = 4
    refinement_max: int = 6
    prism_layers: int = 5
    max_cells: int = 5_000_000
    residual_target: float = 1e-5

    @property
    def cornering(self) -> bool:
        return bool(self.corner_radius_m and self.corner_radius_m > 0)

    def as_dict(self) -> dict[str, Any]:
        return {
            "speed_kph": self.speed_kph,
            "yaw_deg": self.yaw_deg,
            "corner_radius_m": self.corner_radius_m,
            "vehicle_speed_kph": self.vehicle_speed_kph,
            "ride_height_front_mm": self.ride_height_front_mm,
            "ride_height_rear_mm": self.ride_height_rear_mm,
            "air_density": self.air_density,
            "dynamic_viscosity": self.dynamic_viscosity,
            "ref_area": self.ref_area,
            "wheelbase": self.wheelbase,
            "cornering": self.cornering,
        }


def build_context(params: RunParams, geometry: STLGeometry) -> dict[str, Any]:
    """Assemble the full Jinja2 context for a run."""
    bbox = geometry.bounding_box()
    domain = compute_domain(bbox)
    cells_x, cells_y, cells_z = block_mesh_cells(domain)

    ref_area = params.ref_area if params.ref_area else max(geometry.plan_area(), 1e-4)
    ref_length = max(bbox.length, 1e-4)
    turbulence_length = 0.07 * max(bbox.height, 1e-3)

    flow = physics.FlowConditions(
        speed_ms=physics.kph_to_ms(params.speed_kph),
        yaw_deg=params.yaw_deg,
        air_density=params.air_density,
        dynamic_viscosity=params.dynamic_viscosity,
        ref_area=ref_area,
        ref_length=ref_length,
        turbulence_length=turbulence_length,
    )
    ux, uy, uz = flow.velocity_vector
    speed_ms = flow.speed_ms or 1e-6

    # Cornering / MRF
    omega_mrf = 0.0
    if params.cornering:
        veh_kph = params.vehicle_speed_kph or params.speed_kph
        omega_mrf = physics.yaw_rate(physics.kph_to_ms(veh_kph), params.corner_radius_m)

    cx, cy, cz = bbox.center

    return {
        # raw params
        **params.as_dict(),
        # flow / BC values
        "speed_ms": flow.speed_ms,
        "Ux": ux, "Uy": uy, "Uz": uz,
        "nu": flow.nu,
        "reynolds": flow.reynolds,
        "k": flow.k,
        "omega": flow.omega,
        "turbulence_length": turbulence_length,
        "turbulence_intensity": params.turbulence_intensity,
        # forceCoeffs directions (drag aligned with freestream)
        "drag_dir_x": ux / speed_ms,
        "drag_dir_y": uy / speed_ms,
        "cofr_x": cx,
        "ref_area": ref_area,
        "wheelbase": params.wheelbase,
        # domain
        "domain_xmin": domain.xmin, "domain_xmax": domain.xmax,
        "domain_ymin": domain.ymin, "domain_ymax": domain.ymax,
        "domain_zmin": domain.zmin, "domain_zmax": domain.zmax,
        "cells_x": cells_x, "cells_y": cells_y, "cells_z": cells_z,
        # mesh refinement
        "refinement_min": params.refinement_min,
        "refinement_max": params.refinement_max,
        "prism_layers": params.prism_layers,
        "max_cells": params.max_cells,
        "gap_distance": max(bbox.length * 0.25, 1e-3),
        "location_in_mesh_x": cx + bbox.length * 2.0,
        "location_in_mesh_y": cy + bbox.width * 1.5,
        "location_in_mesh_z": cz + bbox.height * 0.5,
        # control
        "max_iterations": params.max_iterations,
        "write_interval": max(params.max_iterations // 8, 1),
        "residual_target": params.residual_target,
        # cornering
        "cornering": params.cornering,
        "omega_mrf": omega_mrf,
        # geometry stats (used by post-processing / reports)
        "bbox": bbox.as_dict(),
    }


def render_case(params: RunParams, geometry: STLGeometry, out_dir: str | Path,
                templates_dir: str | Path = TEMPLATES_DIR) -> Path:
    """Render every case file into out_dir and return the case path."""
    out_dir = Path(out_dir)
    context = build_context(params, geometry)

    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )

    for rel in CASE_FILES:
        template = env.get_template(rel)
        rendered = template.render(**context)
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(rendered, encoding="utf-8")

    return out_dir


def render_to_string(rel_path: str, params: RunParams, geometry: STLGeometry,
                     templates_dir: str | Path = TEMPLATES_DIR) -> str:
    """Render a single template to a string (handy for unit tests)."""
    context = build_context(params, geometry)
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    return env.get_template(rel_path).render(**context)
