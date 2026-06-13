"""Pure-Python STL parsing and geometric measurement.

Deliberately dependency-free (no numpy-stl / pymeshlab) so the testable core
runs anywhere. Supports both binary and ASCII STL. Provides bounding box,
signed mesh volume, plan-view (frontal) areas, and a lightweight manifold check.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class BoundingBox:
    xmin: float
    ymin: float
    zmin: float
    xmax: float
    ymax: float
    zmax: float

    @property
    def length(self) -> float:  # streamwise, +X
        return self.xmax - self.xmin

    @property
    def width(self) -> float:  # lateral, Y
        return self.ymax - self.ymin

    @property
    def height(self) -> float:  # vertical, Z
        return self.zmax - self.zmin

    @property
    def center(self) -> Vec3:
        return (
            0.5 * (self.xmin + self.xmax),
            0.5 * (self.ymin + self.ymax),
            0.5 * (self.zmin + self.zmax),
        )

    @property
    def volume(self) -> float:
        return self.length * self.width * self.height

    def as_dict(self) -> dict[str, float]:
        return {
            "xmin": self.xmin, "ymin": self.ymin, "zmin": self.zmin,
            "xmax": self.xmax, "ymax": self.ymax, "zmax": self.zmax,
            "length": self.length, "width": self.width, "height": self.height,
        }


@dataclass
class STLGeometry:
    """A triangle soup loaded from an STL file."""

    triangles: list[tuple[Vec3, Vec3, Vec3]]
    name: str = "stl"

    # ---- loading -----------------------------------------------------------
    @classmethod
    def from_file(cls, path: str | Path) -> "STLGeometry":
        path = Path(path)
        data = path.read_bytes()
        if cls._looks_ascii(data):
            tris = cls._parse_ascii(data.decode("utf-8", errors="replace"))
        else:
            tris = cls._parse_binary(data)
        if not tris:
            raise ValueError(f"No triangles found in STL: {path}")
        return cls(triangles=tris, name=path.stem)

    @staticmethod
    def _looks_ascii(data: bytes) -> bool:
        head = data[:256].lstrip().lower()
        if not head.startswith(b"solid"):
            return False
        # A binary STL may also start with "solid"; disambiguate by checking
        # whether the declared triangle count matches the file size.
        if len(data) < 84:
            return True
        (n_tri,) = struct.unpack("<I", data[80:84])
        expected = 84 + n_tri * 50
        if expected == len(data):
            return False
        return b"facet" in data[:1024].lower()

    @staticmethod
    def _parse_binary(data: bytes) -> list[tuple[Vec3, Vec3, Vec3]]:
        if len(data) < 84:
            raise ValueError("Binary STL too short")
        (n_tri,) = struct.unpack("<I", data[80:84])
        tris: list[tuple[Vec3, Vec3, Vec3]] = []
        offset = 84
        for _ in range(n_tri):
            chunk = data[offset:offset + 50]
            if len(chunk) < 50:
                break
            # 12 floats: normal(3) + v1(3) + v2(3) + v3(3), then 2-byte attr
            vals = struct.unpack("<12f", chunk[:48])
            v1 = (vals[3], vals[4], vals[5])
            v2 = (vals[6], vals[7], vals[8])
            v3 = (vals[9], vals[10], vals[11])
            tris.append((v1, v2, v3))
            offset += 50
        return tris

    @staticmethod
    def _parse_ascii(text: str) -> list[tuple[Vec3, Vec3, Vec3]]:
        tris: list[tuple[Vec3, Vec3, Vec3]] = []
        verts: list[Vec3] = []
        for line in text.splitlines():
            parts = line.split()
            if len(parts) == 4 and parts[0] == "vertex":
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif parts and parts[0] == "endfacet":
                if len(verts) >= 3:
                    tris.append((verts[0], verts[1], verts[2]))
                verts = []
        return tris

    # ---- measurement -------------------------------------------------------
    def bounding_box(self) -> BoundingBox:
        xs = [v[0] for t in self.triangles for v in t]
        ys = [v[1] for t in self.triangles for v in t]
        zs = [v[2] for t in self.triangles for v in t]
        return BoundingBox(min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))

    def signed_volume(self) -> float:
        """Signed volume via the divergence/tetrahedron method.

        Magnitude is correct for closed surfaces regardless of winding; sign
        depends on orientation. Returns absolute value.
        """
        total = 0.0
        for a, b, c in self.triangles:
            total += (
                a[0] * (b[1] * c[2] - b[2] * c[1])
                - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0])
            ) / 6.0
        return abs(total)

    def surface_area(self) -> float:
        total = 0.0
        for a, b, c in self.triangles:
            total += _tri_area(a, b, c)
        return total

    def frontal_area(self) -> float:
        """Projected area onto the Y-Z plane (area seen by +X freestream)."""
        return self._projected_area(axis=0)

    def plan_area(self) -> float:
        """Projected area onto the X-Y plane (top-down reference area)."""
        return self._projected_area(axis=2)

    def _projected_area(self, axis: int) -> float:
        """Sum of unsigned projected triangle areas / 2 (silhouette estimate).

        For a closed convex body the summed one-sided projected area equals
        twice the silhouette area, so we halve it.
        """
        keep = [i for i in range(3) if i != axis]
        total = 0.0
        for tri in self.triangles:
            p = [(v[keep[0]], v[keep[1]]) for v in tri]
            total += abs(
                (p[1][0] - p[0][0]) * (p[2][1] - p[0][1])
                - (p[2][0] - p[0][0]) * (p[1][1] - p[0][1])
            ) * 0.5
        return total * 0.5

    def is_manifold(self) -> bool:
        """Edge-manifold check: every undirected edge shared by exactly 2 faces.

        Returns True for watertight meshes. Tolerant to small numbers of
        degenerate triangles (which are ignored).
        """
        edge_count: dict[tuple[int, ...], int] = {}
        for a, b, c in self.triangles:
            if _tri_area(a, b, c) <= 1e-18:
                continue
            for u, v in ((a, b), (b, c), (c, a)):
                key = tuple(sorted((_round_key(u), _round_key(v))))
                edge_count[key] = edge_count.get(key, 0) + 1
        if not edge_count:
            return False
        return all(count == 2 for count in edge_count.values())

    def degenerate_count(self) -> int:
        return sum(1 for a, b, c in self.triangles if _tri_area(a, b, c) <= 1e-18)


def _tri_area(a: Vec3, b: Vec3, c: Vec3) -> float:
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    cx = ab[1] * ac[2] - ab[2] * ac[1]
    cy = ab[2] * ac[0] - ab[0] * ac[2]
    cz = ab[0] * ac[1] - ab[1] * ac[0]
    return 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)


def _round_key(v: Vec3, ndigits: int = 6) -> tuple[float, float, float]:
    return (round(v[0], ndigits), round(v[1], ndigits), round(v[2], ndigits))


# ---- synthetic fixture generators (used by tests / Phase 4) ----------------
def write_box_stl(path: str | Path, lx: float, ly: float, lz: float,
                  origin: Vec3 = (0.0, 0.0, 0.0)) -> Path:
    """Write an axis-aligned box as binary STL."""
    ox, oy, oz = origin
    x0, y0, z0 = ox, oy, oz
    x1, y1, z1 = ox + lx, oy + ly, oz + lz
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    quads = [
        (0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
        (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0),
    ]
    tris: list[tuple[Vec3, Vec3, Vec3]] = []
    for a, b, c, d in quads:
        tris.append((v[a], v[b], v[c]))
        tris.append((v[a], v[c], v[d]))
    return _write_binary_stl(path, tris)


def write_sphere_stl(path: str | Path, radius: float = 0.5,
                     center: Vec3 = (0.0, 0.0, 0.0), subdiv: int = 3) -> Path:
    """Write an icosphere as binary STL (closed, manifold)."""
    tris = _icosphere(radius, center, subdiv)
    return _write_binary_stl(path, tris)


def _write_binary_stl(path: str | Path, tris: Sequence[tuple[Vec3, Vec3, Vec3]]) -> Path:
    path = Path(path)
    buf = bytearray(b"\x00" * 80)
    buf += struct.pack("<I", len(tris))
    for a, b, c in tris:
        n = _normal(a, b, c)
        buf += struct.pack("<12fH", *n, *a, *b, *c, 0)
    path.write_bytes(bytes(buf))
    return path


def _normal(a: Vec3, b: Vec3, c: Vec3) -> Vec3:
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    n = (ab[1] * ac[2] - ab[2] * ac[1],
         ab[2] * ac[0] - ab[0] * ac[2],
         ab[0] * ac[1] - ab[1] * ac[0])
    mag = math.sqrt(sum(x * x for x in n)) or 1.0
    return (n[0] / mag, n[1] / mag, n[2] / mag)


def _icosphere(radius: float, center: Vec3, subdiv: int) -> list[tuple[Vec3, Vec3, Vec3]]:
    t = (1.0 + math.sqrt(5.0)) / 2.0
    base = [
        (-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0),
        (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
        (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1),
    ]
    faces = [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ]
    verts = [list(_normalize(p)) for p in base]

    def midpoint(i: int, j: int, cache: dict) -> int:
        key = (min(i, j), max(i, j))
        if key in cache:
            return cache[key]
        m = _normalize(((verts[i][0] + verts[j][0]),
                        (verts[i][1] + verts[j][1]),
                        (verts[i][2] + verts[j][2])))
        verts.append(list(m))
        cache[key] = len(verts) - 1
        return cache[key]

    for _ in range(subdiv):
        cache: dict = {}
        new_faces = []
        for a, b, c in faces:
            ab = midpoint(a, b, cache)
            bc = midpoint(b, c, cache)
            ca = midpoint(c, a, cache)
            new_faces += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = new_faces

    cx, cy, cz = center
    tris: list[tuple[Vec3, Vec3, Vec3]] = []
    for a, b, c in faces:
        tris.append(tuple(
            (cx + verts[i][0] * radius, cy + verts[i][1] * radius, cz + verts[i][2] * radius)
            for i in (a, b, c)
        ))  # type: ignore[arg-type]
    return tris


def _normalize(p: Iterable[float]) -> Vec3:
    x, y, z = p
    mag = math.sqrt(x * x + y * y + z * z) or 1.0
    return (x / mag, y / mag, z / mag)
