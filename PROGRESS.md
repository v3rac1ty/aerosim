# AeroSim Pro — Build Progress

Autonomous build log. Updated after each phase.

## Execution model (important context)

This build was produced **directly** rather than via paid Anthropic API
sub-agent fan-out (the model IDs in the original master prompt — e.g.
`claude-opus-4-6` — are not current, and direct authoring is cheaper and
verifiable). The environment has **no OpenFOAM and no Docker**, so per the
spec's own fallback rule the solver ships with a pluggable backend:

- **`openfoam`** — runs `blockMesh` → `snappyHexMesh` → `simpleFoam` as
  subprocesses, streaming the real log. Used automatically when `simpleFoam`
  is on `PATH`.
- **`mock`** — a deterministic, geometry-aware physics model that emits the
  **same `forceCoeffs` log format** the real solver does, so the entire stack
  (validation → queue → streaming → post-process → results → artefacts →
  downloads) is exercised end-to-end. Calibrated so a unit sphere returns
  Cd ≈ 0.47.

`SOLVER_BACKEND=auto` (default) picks `openfoam` if available, else `mock`.

---

## Phase 0 — Scaffold ✅

Monorepo layout: `frontend/ backend/ solver/ infra/ tests/ .github/`.
`.env.example`, `.gitignore`, `docker-compose.yml` (redis + postgres + minio +
backend + worker + frontend), CI workflow (`ruff` + solver pytest + backend
pytest w/ `--cov-fail-under=90` + frontend build + Playwright).

## Phase 1 — Backend core ✅

FastAPI app (`backend/app`):
- `POST /api/runs` — multipart STL + JSON params, streamed upload with a hard
  size cap, STL validation, storage upload, run row, enqueue.
- `GET /api/runs/{id}`, `GET /api/runs` (paginated, per-user),
  `DELETE /api/runs/{id}`.
- `GET /api/runs/{id}/download/{json|csv|vtk|png|log}`.
- `WS /api/runs/{id}/stream` — live residual log (JWT-checked on connect).
- Models (`Run`) via SQLAlchemy 2.0; Pydantic v2 param validation with ranges.
- Pluggable **storage** (S3/MinIO via boto3, else local FS) and **broker**
  (in-process thread-safe buffer, Redis-ready) and **worker** (Celery when
  `REDIS_URL` set, else threaded eager runner).
- Stdlib **HS256 JWT** + auth dependency (optional in dev).
- Artefact generation: JSON, CSV, legacy-VTK surface w/ Cp scalar, and a
  hand-rolled PNG Cp colour-bar — all stdlib, no native deps.

**Tests:** 29 passed · **coverage 92%** (target ≥90%). Includes full
upload→solve→results lifecycle, all four downloads, WebSocket streaming,
cornering run, validation, security, storage path-traversal.

## Phase 2 — CFD solver templates ✅

Jinja2 case under `solver/templates/`: `0/{U,p,k,omega,nut}`,
`constant/{turbulenceProperties (k-ω SST), transportProperties, MRFProperties}`,
`system/{blockMeshDict, snappyHexMeshDict, controlDict (forceCoeffs),
fvSchemes, fvSolution}`. Plus pure-Python `geometry.py` (binary+ASCII STL,
bbox, volume, manifold check, synthetic sphere/box generators), `physics.py`
(Re, ν, lateral-g, yaw-rate, inlet vector, k/ω), `domain_sizing.py`
(5×/15×/4×/5× auto-domain), `render.py`, `postprocess.py`, `mock_solver.py`,
`run.py`. Cornering switches `controlDict` to `MRFSimpleFoam` with
ω = V/R.

**Tests:** 34 passed. Includes coefficient extraction from a known OpenFOAM log
fixture, template-string assertions, MRF ω = 0.5 rad/s check, and sphere
Cd ≈ 0.47.

## Phase 3 — Frontend 🟡 (scaffold runnable; 3D viewer pending)

React 18 + Vite + TS + Tailwind. Three-panel responsive layout
(22% / 52% / 26%, collapsing grid). Left: STL dropzone, wind-speed slider +
numeric, interactive **SVG wind rose** (bidirectional with numeric yaw),
cornering toggle with live lateral-g, ride-height inputs, air-density presets,
RUN button (disabled until STL). Centre: viewer stage with view-mode toolbar,
floating wind arrow, Cp legend. Right: KPI cards, residual sparkline (fed from
parsed WS lines), JSON/CSV/VTK/PNG downloads, run-history list. Typed API
client + WebSocket residual parser.

**Verified:** `tsc --noEmit` strict + `vite build` clean; **5 Playwright smoke
tests passed** (layout, disabled run button, wind-rose drag → yaw, speed
slider, cornering reveal).

**Pending (next pass):** Three.js STL mesh + OrbitControls preview, pressure
colour-map on faces, VTK.js streamline tubes, recharts residual chart, diff
mode, share permalink, and a live full-stack Playwright upload→results test.

## Phase 4 — Integration 🟡

Frontend ↔ backend wired (Vite proxy). Synthetic STL fixtures (sphere/box)
generated programmatically — no binary blobs. Full E2E upload→solve→results
verified via FastAPI TestClient (sphere Cd ≈ 0.47, mock backend). `docker
compose` config authored but not yet smoke-run here (no Docker in this env).

## Phases 5–7 — Debug loop / audit / tag ⏳ (not started)

Security audit (Phase 6) and MVP tag (Phase 7) pending frontend completion.

---

## Test summary

| Suite              | Result            |
|--------------------|-------------------|
| solver (pytest)    | 34 passed         |
| backend (pytest)   | 29 passed, 92% cov|
| frontend build     | clean (strict TS) |
| frontend Playwright| 5 passed          |

## Known issues / limitations

- Real OpenFOAM path (`_run_openfoam`) is written but unexercised here (no
  solver installed); it needs validation on a machine with OpenFOAM 10/v2312.
- Mock coefficients are physically *plausible*, not CFD-accurate — they exist
  to exercise the stack, and are clearly labelled `"backend": "mock"` in
  results.
- PyMeshLab auto-repair and VTK Python pressure rendering are optional and not
  installed (no clean wheels on Python 3.14); pure-Python fallbacks are used.
- Frontend 3D (Three.js/VTK.js) and recharts not yet implemented.
- `docker-compose.yml` and Helm/Terraform are authored but not deployed.
