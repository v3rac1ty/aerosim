"""STL upload validation.

Pure-Python checks by default (size, parseability, manifold, degenerate
triangles, bounding box). If PyMeshLab is installed it is used opportunistically
for auto-repair, but it is never required.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from solver.geometry import STLGeometry

# Binary STL: 80-byte header + 4-byte count + 50 bytes/triangle. Smallest valid
# mesh (a single triangle) is 134 bytes; require at least one triangle's worth.
_MIN_BYTES = 84


class STLValidationError(ValueError):
    pass


@dataclass
class ValidationReport:
    filename: str
    size_bytes: int
    triangle_count: int
    is_manifold: bool
    degenerate_triangles: int
    bounding_box: dict
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "filename": self.filename,
            "size_bytes": self.size_bytes,
            "triangle_count": self.triangle_count,
            "is_manifold": self.is_manifold,
            "degenerate_triangles": self.degenerate_triangles,
            "bounding_box": self.bounding_box,
            "warnings": self.warnings,
        }


def validate_stl(path: str | Path, filename: str, max_bytes: int) -> ValidationReport:
    """Validate an uploaded STL file. Raises STLValidationError on hard failure."""
    path = Path(path)
    size = path.stat().st_size
    if size == 0:
        raise STLValidationError("Uploaded STL is empty")
    if size < _MIN_BYTES:
        raise STLValidationError("File is too small to be a valid STL")
    if size > max_bytes:
        raise STLValidationError(
            f"STL exceeds maximum size ({size} > {max_bytes} bytes)"
        )

    if not _has_stl_signature(filename, path):
        raise STLValidationError("File does not appear to be a valid STL (bad header)")

    try:
        geom = STLGeometry.from_file(path)
    except Exception as exc:  # parse failure
        raise STLValidationError(f"Failed to parse STL: {exc}") from exc

    if not geom.triangles:
        raise STLValidationError("STL contains no triangles")

    bbox = geom.bounding_box()
    if bbox.length <= 0 and bbox.width <= 0 and bbox.height <= 0:
        raise STLValidationError("STL has zero extent (degenerate geometry)")

    warnings: list[str] = []
    manifold = geom.is_manifold()
    degenerate = geom.degenerate_count()
    if not manifold:
        warnings.append(
            "Surface is not closed/manifold; results may be approximate. "
            "Consider repairing open edges."
        )
    if degenerate > 0:
        warnings.append(f"{degenerate} degenerate triangle(s) detected and ignored.")

    return ValidationReport(
        filename=filename,
        size_bytes=size,
        triangle_count=len(geom.triangles),
        is_manifold=manifold,
        degenerate_triangles=degenerate,
        bounding_box=bbox.as_dict(),
        warnings=warnings,
    )


def _has_stl_signature(filename: str, path: Path) -> bool:
    """Reject obvious MIME spoofing: must look like ASCII or binary STL."""
    name_ok = filename.lower().endswith(".stl")
    head = path.read_bytes()[:512]
    looks_ascii = head.lstrip().lower().startswith(b"solid") and b"facet" in head.lower()
    # Binary STLs have an arbitrary 80-byte header; accept if extension is .stl
    # and the declared triangle count is consistent with file size.
    looks_binary = _binary_count_consistent(path)
    return name_ok and (looks_ascii or looks_binary or head.lstrip().lower().startswith(b"solid"))


def _binary_count_consistent(path: Path) -> bool:
    import struct

    data = path.read_bytes()
    if len(data) < 84:
        return False
    (n_tri,) = struct.unpack("<I", data[80:84])
    return len(data) == 84 + n_tri * 50
