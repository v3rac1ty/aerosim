"""Solve execution: Celery task with a threaded eager fallback.

When REDIS_URL is set the work runs as a Celery task; otherwise it runs in a
daemon thread so the platform is fully functional with zero infrastructure
(used for local dev, CI, and the Phase-4 end-to-end test).
"""

from __future__ import annotations

import json
import threading
import traceback
from pathlib import Path

from solver import run as solver_run
from solver.render import RunParams

from .broker import broker
from .config import get_settings
from .db import SessionLocal
from .models import Run, RunStatus
from .services import artifacts
from .storage import get_storage

# ---- optional Celery app ---------------------------------------------------
_settings = get_settings()
celery_app = None
if _settings.use_redis:  # pragma: no cover - requires Redis
    try:
        from celery import Celery

        celery_app = Celery(
            "aerosim", broker=_settings.redis_url, backend=_settings.redis_url
        )
        celery_app.conf.task_serializer = "json"

        @celery_app.task(name="aerosim.run_simulation")
        def _celery_run(run_id: str) -> str:
            execute_run(run_id)
            return run_id
    except Exception:
        celery_app = None


def enqueue(run_id: str) -> None:
    """Dispatch a run to Celery, or to a background thread if no broker."""
    if celery_app is not None:  # pragma: no cover - requires Redis
        celery_app.send_task("aerosim.run_simulation", args=[run_id])
        return
    thread = threading.Thread(target=execute_run, args=(run_id,), daemon=True)
    thread.start()


def _to_solver_params(params: dict) -> RunParams:
    fields = {
        "speed_kph", "yaw_deg", "corner_radius_m", "vehicle_speed_kph",
        "ride_height_front_mm", "ride_height_rear_mm", "air_density",
        "dynamic_viscosity", "ref_area", "wheelbase", "max_iterations",
    }
    return RunParams(**{k: v for k, v in params.items() if k in fields and v is not None})


def execute_run(run_id: str) -> None:
    """Run the full solve for a queued run and persist results + artefacts."""
    settings = get_settings()
    storage = get_storage(settings)
    session = SessionLocal()
    workdir = Path(settings.solver_workdir) / "runs" / run_id
    workdir.mkdir(parents=True, exist_ok=True)

    try:
        run = session.get(Run, run_id)
        if run is None:
            return
        run.status = RunStatus.running.value
        session.commit()

        params = json.loads(run.params_json or "{}")
        solver_params = _to_solver_params(params)

        stl_local = workdir / "input.stl"
        storage.download_to(run.stl_key, stl_local)

        def on_log(line: str) -> None:
            broker.publish(run_id, line)

        results = solver_run.solve(
            solver_params, stl_local, workdir,
            on_log=on_log, backend=settings.solver_backend,
        )

        _write_artefacts(storage, run_id, run.stl_filename, results, stl_local, workdir)

        run.results_json = json.dumps(results)
        run.elapsed_s = float(results.get("solver", {}).get("elapsed_s", 0.0))
        run.status = RunStatus.complete.value
        session.commit()
        broker.publish(run_id, f"RESULT {json.dumps(results['coefficients'])}")
    except Exception as exc:  # noqa: BLE001 - record any failure on the run
        session.rollback()
        run = session.get(Run, run_id)
        if run is not None:
            run.status = RunStatus.failed.value
            run.error = f"{exc}\n{traceback.format_exc()}"
            session.commit()
        broker.publish(run_id, f"ERROR {exc}")
    finally:
        broker.close(run_id)
        session.close()


def _write_artefacts(storage, run_id: str, stl_filename: str, results: dict,
                     stl_local: Path, workdir: Path) -> None:
    from solver.geometry import STLGeometry

    geom = STLGeometry.from_file(stl_local)
    prefix = f"runs/{run_id}"

    storage.put_bytes(
        f"{prefix}/results.json",
        artifacts.results_to_json(results, run_id, stl_filename).encode(),
    )
    storage.put_bytes(f"{prefix}/results.csv", artifacts.results_to_csv(results).encode())
    storage.put_bytes(
        f"{prefix}/surface.vtk", artifacts.geometry_to_vtk(geom, results).encode()
    )
    png_path = workdir / "pressure.png"
    artifacts.write_pressure_png(png_path)
    storage.put_file(f"{prefix}/pressure.png", png_path)

    log_path = workdir / "case" / "log.simpleFoam"
    if log_path.exists():
        storage.put_file(f"{prefix}/log.txt", log_path)
