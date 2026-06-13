# AeroSim Pro — Infrastructure

Infrastructure-as-Code stubs for deploying AeroSim Pro. These are starting
points for the v1.x production rollout, not yet production-hardened.

- `helm/` — Kubernetes chart for the backend API, Celery workers, Redis,
  Postgres, and MinIO. KEDA autoscaling of solver pods is wired to queue depth.
- `terraform/` — cloud foundation: VPC, EKS, S3 bucket (private), and IAM.

## Local development

For local development you do **not** need any of this — use the root
`docker-compose.yml`, which brings up Redis, Postgres, MinIO, the backend, a
Celery worker, and the frontend.

```bash
cp .env.example .env
docker compose up --build
```

The backend also runs fully standalone with **zero** external services: SQLite
for the DB, a local-filesystem object store, an in-process log broker, and a
threaded eager worker. This is what the test suite and CI use.
