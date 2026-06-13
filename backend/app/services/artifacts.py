"""Generate downloadable result artefacts: JSON, CSV, VTK, PNG.

All encoders are pure-Python (stdlib only). The pressure PNG is a synthesised
Cp colour-map preview; with the mock backend it is representative rather than a
true field, and is clearly labelled as such in the run metadata.
"""

from __future__ import annotations

import csv
import io
import json
import struct
import zlib
from pathlib import Path

from solver.geometry import STLGeometry


def results_to_json(results: dict, run_id: str, stl_filename: str) -> str:
    payload = {"run_id": run_id, "geometry": stl_filename, **results}
    return json.dumps(payload, indent=2)


def results_to_csv(results: dict) -> str:
    coeffs = results.get("coefficients", {})
    forces = results.get("forces_N", {})
    balance = results.get("balance_pct", {})
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Cd", "Cl_total", "Cl_front", "Cl_rear", "Cs", "Cm",
        "drag_N", "downforce_N", "balance_front_pct", "balance_rear_pct",
    ])
    writer.writerow([
        coeffs.get("Cd"), coeffs.get("Cl_total"), coeffs.get("Cl_front"),
        coeffs.get("Cl_rear"), coeffs.get("Cs"), coeffs.get("Cm"),
        forces.get("drag"), forces.get("downforce"),
        balance.get("front"), balance.get("rear"),
    ])
    return buf.getvalue()


def geometry_to_vtk(geometry: STLGeometry, results: dict) -> str:
    """Legacy ASCII VTK polydata of the surface with a synthesised Cp scalar.

    Cp is derived from vertical position as a smooth stand-in field so the
    download is a valid, renderable .vtk even with the mock backend.
    """
    verts: list[tuple[float, float, float]] = []
    index: dict[tuple, int] = {}
    faces: list[tuple[int, int, int]] = []
    for tri in geometry.triangles:
        face_ids = []
        for v in tri:
            key = (round(v[0], 6), round(v[1], 6), round(v[2], 6))
            if key not in index:
                index[key] = len(verts)
                verts.append(v)
            face_ids.append(index[key])
        faces.append(tuple(face_ids))  # type: ignore[arg-type]

    zs = [v[2] for v in verts] or [0.0]
    zmin, zmax = min(zs), max(zs)
    span = (zmax - zmin) or 1.0

    lines = [
        "# vtk DataFile Version 3.0",
        f"AeroSim Pro surface Cp (Cd={results.get('coefficients', {}).get('Cd')})",
        "ASCII",
        "DATASET POLYDATA",
        f"POINTS {len(verts)} float",
    ]
    lines += [f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in verts]
    lines.append(f"POLYGONS {len(faces)} {len(faces) * 4}")
    lines += [f"3 {a} {b} {c}" for a, b, c in faces]
    lines.append(f"POINT_DATA {len(verts)}")
    lines.append("SCALARS Cp float 1")
    lines.append("LOOKUP_TABLE default")
    for _, _, z in verts:
        # Map height to a plausible Cp band [1, -4]: stagnation high, suction low.
        cp = 1.0 - 5.0 * ((z - zmin) / span)
        lines.append(f"{cp:.4f}")
    return "\n".join(lines) + "\n"


def write_pressure_png(path: str | Path, width: int = 480, height: int = 64) -> Path:
    """Write a hot-cold Cp colour-bar PNG (valid PNG, stdlib only)."""
    raw = bytearray()
    for _y in range(height):
        raw.append(0)  # PNG filter type 0 per scanline
        for x in range(width):
            t = x / (width - 1)
            r, g, b = _hot_cold(t)
            raw += bytes((r, g, b))
    png = _encode_png(bytes(raw), width, height)
    path = Path(path)
    path.write_bytes(png)
    return path


def _hot_cold(t: float) -> tuple[int, int, int]:
    """Blue (low Cp / suction) -> red (high Cp / stagnation)."""
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        f = t / 0.5
        return (int(255 * f), int(255 * f), 255)
    f = (t - 0.5) / 0.5
    return (255, int(255 * (1 - f)), int(255 * (1 - f)))


def _encode_png(raw: bytes, width: int, height: int) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8-bit RGB
    idat = zlib.compress(raw, 9)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
