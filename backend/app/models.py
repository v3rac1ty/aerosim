"""Database models and Pydantic schemas for runs."""

from __future__ import annotations

import enum
import json
from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import DateTime, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class RunStatus(str, enum.Enum):
    queued = "queued"
    meshing = "meshing"
    running = "running"
    complete = "complete"
    failed = "failed"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True, default="anonymous")
    status: Mapped[str] = mapped_column(String(16), default=RunStatus.queued.value)
    stl_filename: Mapped[str] = mapped_column(String(512), default="")
    stl_key: Mapped[str] = mapped_column(String(512), default="")
    params_json: Mapped[str] = mapped_column(Text, default="{}")
    results_json: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    elapsed_s: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    def to_public(self) -> "RunOut":
        return RunOut(
            run_id=self.id,
            user_id=self.user_id,
            status=self.status,
            stl_filename=self.stl_filename,
            params=json.loads(self.params_json or "{}"),
            results=json.loads(self.results_json) if self.results_json else None,
            error=self.error or None,
            elapsed_s=self.elapsed_s,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


# ---- Pydantic schemas ------------------------------------------------------
class RunParamsIn(BaseModel):
    """Validated user-supplied simulation parameters."""

    speed_kph: float = Field(200.0, ge=0, le=300)
    yaw_deg: float = Field(0.0, ge=0, le=360)
    corner_radius_m: float | None = Field(None, ge=1, le=2000)
    vehicle_speed_kph: float | None = Field(None, ge=0, le=340)
    ride_height_front_mm: float = Field(30.0, ge=5, le=120)
    ride_height_rear_mm: float = Field(40.0, ge=5, le=120)
    air_density: float = Field(1.225, ge=1.0, le=1.4)
    dynamic_viscosity: float = Field(1.789e-5, gt=0)
    wheelbase: float = Field(3.6, gt=0, le=10)
    ref_area: float | None = Field(None, gt=0)
    max_iterations: int = Field(800, ge=50, le=5000)

    @field_validator("yaw_deg")
    @classmethod
    def normalise_yaw(cls, v: float) -> float:
        return v % 360.0


class RunOut(BaseModel):
    run_id: str
    user_id: str
    status: str
    stl_filename: str
    params: dict
    results: dict | None = None
    error: str | None = None
    elapsed_s: float
    created_at: datetime
    updated_at: datetime


class RunCreated(BaseModel):
    run_id: str
    status: str


class RunList(BaseModel):
    items: list[RunOut]
    total: int
    page: int
    page_size: int
