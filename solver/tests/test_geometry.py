import math

from solver import geometry


def test_box_bounding_box(box_stl):
    g = geometry.STLGeometry.from_file(box_stl)
    bbox = g.bounding_box()
    assert math.isclose(bbox.length, 4.0, rel_tol=1e-6)
    assert math.isclose(bbox.width, 2.0, rel_tol=1e-6)
    assert math.isclose(bbox.height, 1.0, rel_tol=1e-6)


def test_box_volume_fills_bbox(box_stl):
    g = geometry.STLGeometry.from_file(box_stl)
    # A solid box should fill its bounding box exactly.
    assert math.isclose(g.signed_volume(), 8.0, rel_tol=1e-6)


def test_box_is_manifold(box_stl):
    g = geometry.STLGeometry.from_file(box_stl)
    assert g.is_manifold() is True


def test_sphere_volume_ratio(sphere_stl):
    g = geometry.STLGeometry.from_file(sphere_stl)
    bbox = g.bounding_box()
    fill = g.signed_volume() / bbox.volume
    # Icosphere approaches pi/6 ~= 0.5236 from below.
    assert 0.48 < fill < 0.53


def test_sphere_is_manifold(sphere_stl):
    g = geometry.STLGeometry.from_file(sphere_stl)
    assert g.is_manifold() is True


def test_ascii_roundtrip(tmp_path):
    ascii_stl = tmp_path / "tri.stl"
    ascii_stl.write_text(
        "solid t\n"
        "facet normal 0 0 1\n outer loop\n"
        "  vertex 0 0 0\n  vertex 1 0 0\n  vertex 0 1 0\n"
        " endloop\nendfacet\nendsolid t\n"
    )
    g = geometry.STLGeometry.from_file(ascii_stl)
    assert len(g.triangles) == 1


def test_degenerate_detection(tmp_path):
    path = tmp_path / "box.stl"
    geometry.write_box_stl(path, 1.0, 1.0, 1.0)
    g = geometry.STLGeometry.from_file(path)
    assert g.degenerate_count() == 0
