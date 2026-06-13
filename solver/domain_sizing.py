"""Auto-size the wind-tunnel domain from an STL bounding box.

Convention (spec section 05, step 3):
  5x body length upstream, 15x downstream, 4x width either side, 5x height above.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .geometry import BoundingBox

UPSTREAM = 5.0
DOWNSTREAM = 15.0
SIDE = 4.0
TOP = 5.0


@dataclass(frozen=True)
class Domain:
    xmin: float
    xmax: float
    ymin: float
    ymax: float
    zmin: float
    zmax: float

    @property
    def length(self) -> float:
        return self.xmax - self.xmin

    @property
    def width(self) -> float:
        return self.ymax - self.ymin

    @property
    def height(self) -> float:
        return self.zmax - self.zmin

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def compute_domain(bbox: BoundingBox,
                   upstream: float = UPSTREAM,
                   downstream: float = DOWNSTREAM,
                   side: float = SIDE,
                   top: float = TOP) -> Domain:
    """Return the wind-tunnel box. Ground plane sits at the body's zmin."""
    length = max(bbox.length, 1e-6)
    width = max(bbox.width, 1e-6)

    return Domain(
        xmin=bbox.xmin - upstream * length,
        xmax=bbox.xmax + downstream * length,
        ymin=bbox.ymin - side * width,
        ymax=bbox.ymax + side * width,
        zmin=bbox.zmin,                       # ground plane (rolling road)
        zmax=bbox.zmax + top * bbox.height,
    )


def block_mesh_cells(domain: Domain, target_base_cell_m: float = 0.0) -> tuple[int, int, int]:
    """Background Cartesian cell counts for blockMeshDict.

    If target_base_cell_m <= 0, choose a base cell so the longest domain edge
    gets ~40 cells, clamped to a sane range.
    """
    longest = max(domain.length, domain.width, domain.height)
    if target_base_cell_m <= 0:
        target_base_cell_m = longest / 40.0
    target_base_cell_m = max(target_base_cell_m, 1e-4)

    def cells(extent: float) -> int:
        return max(1, round(extent / target_base_cell_m))

    return cells(domain.length), cells(domain.width), cells(domain.height)
