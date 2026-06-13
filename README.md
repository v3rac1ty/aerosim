# AeroSim Pro

Realistic Formula 1 aero simulator — a browser-based aerodynamic simulation
platform for motorsport (F1, F2, GT, WEC). Upload an STL, set wind/cornering
conditions, run an OpenFOAM RANS solve, and get Cd / Cl / Cm / Cs coefficients,
pressure maps, and downloadable results.

> **Status:** MVP in progress. Backend + solver core are complete and tested;
> frontend is a runnable scaffold (3D viewer pending). See [PROGRESS.md](PROGRESS.md).

## Repo layout

```
backend/   FastAPI + Celery API, worker, storage, auth, artefacts
solver/    Pure-Python STL/physics core + OpenFOAM Jinja2 templates + mock solver
frontend/  React 18 + Vite + Tailwind three-panel dashboard
infra/     Helm chart + Terraform stubs
```

## Quick start (no external services needed)

The backend runs fully standalone: SQLite, local-filesystem object store,
in-process broker, threaded worker, and a physics mock solver (used because this
machine has no OpenFOAM).

```bash
python -m venv .venv
. .venv/Scripts/Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -e "backend[dev]"

# run the API
cd backend && uvicorn app.main:app --reload

# in another shell: the frontend
cd frontend && npm install && npm run dev   # http://localhost:5173
```

## Tests

```bash
pytest solver/tests -q                      # solver core (34 tests)
cd backend && pytest tests --cov=app -q     # backend (29 tests, 92% cov)
cd frontend && npm run build                # strict typecheck + build
cd frontend && npx playwright test          # E2E smoke tests
```

## Production stack

`docker compose up --build` brings up Redis, Postgres, MinIO, the API, a Celery
worker, and the frontend. When `simpleFoam` is on `PATH` the real OpenFOAM
toolchain runs automatically; otherwise the mock backend is used. Configure via
`.env` (see [`.env.example`](.env.example)).
