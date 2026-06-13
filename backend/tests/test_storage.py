import pytest

from app.storage import LocalStorage


def test_put_and_read(tmp_path):
    s = LocalStorage(tmp_path)
    s.put_bytes("runs/r1/a.txt", b"hello")
    assert s.exists("runs/r1/a.txt")
    assert s.read_bytes("runs/r1/a.txt") == b"hello"


def test_put_file_roundtrip(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"\x00\x01\x02")
    s = LocalStorage(tmp_path / "store")
    s.put_file("k/blob.bin", src)
    assert s.read_bytes("k/blob.bin") == b"\x00\x01\x02"


def test_path_traversal_rejected(tmp_path):
    s = LocalStorage(tmp_path)
    with pytest.raises(ValueError):
        s.put_bytes("../escape.txt", b"x")
    with pytest.raises(ValueError):
        s.read_bytes("../../etc/passwd")


def test_missing_key_raises(tmp_path):
    s = LocalStorage(tmp_path)
    with pytest.raises(FileNotFoundError):
        s.read_bytes("nope.txt")
