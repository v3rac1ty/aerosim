import json
import time


def _create(client, stl_bytes, params=None):
    params = params or {"speed_kph": 200, "yaw_deg": 0}
    return client.post(
        "/api/runs",
        files={"file": ("sphere.stl", stl_bytes, "application/octet-stream")},
        data={"params": json.dumps(params)},
    )


def _wait_complete(client, run_id, timeout=30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = client.get(f"/api/runs/{run_id}")
        body = r.json()
        if body["status"] in ("complete", "failed"):
            return body
        time.sleep(0.1)
    raise AssertionError("run did not complete in time")


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_create_run_validates_params(client, sphere_bytes):
    r = client.post(
        "/api/runs",
        files={"file": ("sphere.stl", sphere_bytes, "application/octet-stream")},
        data={"params": json.dumps({"speed_kph": 9999})},  # out of range
    )
    assert r.status_code == 422


def test_create_run_rejects_bad_stl(client):
    r = client.post(
        "/api/runs",
        files={"file": ("x.stl", b"not an stl", "application/octet-stream")},
        data={"params": "{}"},
    )
    assert r.status_code == 422


def test_full_run_lifecycle(client, sphere_bytes):
    r = _create(client, sphere_bytes, {"speed_kph": 200, "yaw_deg": 0})
    assert r.status_code == 201
    run_id = r.json()["run_id"]
    assert r.json()["status"] == "queued"

    body = _wait_complete(client, run_id)
    assert body["status"] == "complete", body.get("error")
    cd = body["results"]["coefficients"]["Cd"]
    assert 0.42 < cd < 0.52  # sphere
    assert body["results"]["solver"]["backend"] == "mock"
    assert body["elapsed_s"] >= 0


def test_list_and_get(client, sphere_bytes):
    run_id = _create(client, sphere_bytes).json()["run_id"]
    _wait_complete(client, run_id)
    listing = client.get("/api/runs?page=1&page_size=20").json()
    assert listing["total"] >= 1
    assert any(item["run_id"] == run_id for item in listing["items"])


def test_downloads(client, sphere_bytes):
    run_id = _create(client, sphere_bytes).json()["run_id"]
    _wait_complete(client, run_id)
    for kind, ctype in [("json", "application/json"), ("csv", "text/csv"),
                        ("vtk", "text/plain"), ("png", "image/png")]:
        r = client.get(f"/api/runs/{run_id}/download/{kind}")
        assert r.status_code == 200, kind
        assert ctype in r.headers["content-type"]
        assert len(r.content) > 0
    # PNG magic
    png = client.get(f"/api/runs/{run_id}/download/png").content
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_download_unknown_kind(client, sphere_bytes):
    run_id = _create(client, sphere_bytes).json()["run_id"]
    _wait_complete(client, run_id)
    assert client.get(f"/api/runs/{run_id}/download/exe").status_code == 404


def test_delete_run(client, sphere_bytes):
    run_id = _create(client, sphere_bytes).json()["run_id"]
    _wait_complete(client, run_id)
    assert client.delete(f"/api/runs/{run_id}").status_code == 204
    assert client.get(f"/api/runs/{run_id}").status_code == 404


def test_websocket_streams_residuals(client, sphere_bytes):
    run_id = _create(client, sphere_bytes).json()["run_id"]
    received = []
    with client.websocket_connect(f"/api/runs/{run_id}/stream") as ws:
        try:
            for _ in range(5):
                received.append(ws.receive_text())
        except Exception:
            pass
    _wait_complete(client, run_id)
    assert len(received) >= 1


def test_cornering_run(client, box_bytes):
    run_id = _create(
        client, box_bytes,
        {"speed_kph": 150, "corner_radius_m": 80, "vehicle_speed_kph": 150},
    ).json()["run_id"]
    body = _wait_complete(client, run_id)
    assert body["status"] == "complete", body.get("error")
    assert body["params"]["corner_radius_m"] == 80
