import pytest

from app.validation import STLValidationError, validate_stl


def test_valid_sphere(tmp_path, sphere_bytes):
    p = tmp_path / "s.stl"
    p.write_bytes(sphere_bytes)
    report = validate_stl(p, "s.stl", max_bytes=500 * 1024 * 1024)
    assert report.triangle_count > 0
    assert report.is_manifold is True
    assert report.bounding_box["length"] > 0


def test_empty_file(tmp_path):
    p = tmp_path / "e.stl"
    p.write_bytes(b"")
    with pytest.raises(STLValidationError):
        validate_stl(p, "e.stl", max_bytes=1000)


def test_oversize(tmp_path, sphere_bytes):
    p = tmp_path / "s.stl"
    p.write_bytes(sphere_bytes)
    with pytest.raises(STLValidationError):
        validate_stl(p, "s.stl", max_bytes=10)


def test_non_stl_name(tmp_path, sphere_bytes):
    p = tmp_path / "s.bin"
    p.write_bytes(sphere_bytes)
    with pytest.raises(STLValidationError):
        validate_stl(p, "malware.exe", max_bytes=500 * 1024 * 1024)


def test_garbage_content(tmp_path):
    p = tmp_path / "g.stl"
    p.write_bytes(b"this is definitely not an stl file at all, just text" * 4)
    with pytest.raises(STLValidationError):
        validate_stl(p, "g.stl", max_bytes=500 * 1024 * 1024)
