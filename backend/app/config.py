"""Runtime configuration, sourced from environment variables.

Deliberately dependency-light (stdlib only) so the backend boots with sensible
local defaults and no external services required for development or tests.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Ensure the monorepo root is importable so `import solver` works regardless of
# the working directory uvicorn/celery/pytest is launched from.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _split_csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass
class Settings:
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite:///{(REPO_ROOT / '.aerosim_work' / 'aerosim.db').as_posix()}"
        )
    )
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", ""))

    # Storage
    s3_endpoint: str = field(default_factory=lambda: os.getenv("S3_ENDPOINT", ""))
    s3_bucket: str = field(default_factory=lambda: os.getenv("S3_BUCKET", "aerosim-runs"))
    s3_access_key: str = field(default_factory=lambda: os.getenv("S3_ACCESS_KEY", ""))
    s3_secret_key: str = field(default_factory=lambda: os.getenv("S3_SECRET_KEY", ""))
    s3_region: str = field(default_factory=lambda: os.getenv("S3_REGION", "us-east-1"))

    # Solver
    solver_backend: str = field(default_factory=lambda: os.getenv("SOLVER_BACKEND", "auto"))
    solver_workdir: str = field(
        default_factory=lambda: os.getenv(
            "SOLVER_WORKDIR", str(REPO_ROOT / ".aerosim_work")
        )
    )
    solver_max_iterations: int = field(
        default_factory=lambda: int(os.getenv("SOLVER_MAX_ITERATIONS", "800"))
    )

    # Auth
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-insecure-secret"))
    jwt_algorithm: str = field(default_factory=lambda: os.getenv("JWT_ALGORITHM", "HS256"))
    jwt_expire_minutes: int = field(
        default_factory=lambda: int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    )
    auth_required: bool = field(
        default_factory=lambda: os.getenv("AUTH_REQUIRED", "false").lower() == "true"
    )

    # Uploads
    max_stl_bytes: int = field(
        default_factory=lambda: int(os.getenv("MAX_STL_BYTES", str(500 * 1024 * 1024)))
    )

    # CORS
    cors_origins: list[str] = field(
        default_factory=lambda: _split_csv(
            os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000")
        )
    )

    @property
    def storage_dir(self) -> Path:
        return Path(self.solver_workdir) / "storage"

    @property
    def use_redis(self) -> bool:
        return bool(self.redis_url)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.solver_workdir).mkdir(parents=True, exist_ok=True)
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    return settings
