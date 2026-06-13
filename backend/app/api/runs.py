"""Run API: create, fetch, list, delete, download artefacts, stream residuals."""

from __future__ import annotations

import json
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Query, Response,
    UploadFile, WebSocket, WebSocketDisconnect, status,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..broker import broker
from ..config import Settings, get_settings
from ..db import get_session
from ..models import Run, RunCreated, RunList, RunOut, RunParamsIn, RunStatus
from ..security import get_current_user, user_from_token_string
from ..storage import get_storage
from ..validation import STLValidationError, validate_stl
from ..worker import enqueue

router = APIRouter(prefix="/api/runs", tags=["runs"])

_DOWNLOAD_KINDS = {
    "json": ("results.json", "application/json"),
    "csv": ("results.csv", "text/csv"),
    "vtk": ("surface.vtk", "text/plain"),
    "png": ("pressure.png", "image/png"),
    "log": ("log.txt", "text/plain"),
}


def _new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"run_{stamp}_{uuid.uuid4().hex[:10]}"


@router.post("", response_model=RunCreated, status_code=status.HTTP_201_CREATED)
async def create_run(
    file: UploadFile = File(...),
    params: str = Form("{}"),
    user_id: str = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> RunCreated:
    # Validate parameters.
    try:
        parsed = RunParamsIn.model_validate_json(params)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid params: {exc}") from exc

    # Stream upload to a temp file with a hard size cap (avoid memory blow-up).
    suffix = Path(file.filename or "upload.stl").suffix or ".stl"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    written = 0
    try:
        while chunk := await file.read(1 << 20):
            written += len(chunk)
            if written > settings.max_stl_bytes:
                raise HTTPException(status_code=413, detail="STL exceeds maximum size")
            tmp.write(chunk)
        tmp.close()

        safe_name = Path(file.filename or "upload.stl").name  # strip path traversal
        try:
            report = validate_stl(tmp.name, safe_name, settings.max_stl_bytes)
        except STLValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        run_id = _new_run_id()
        storage = get_storage(settings)
        stl_key = f"runs/{run_id}/input.stl"
        storage.put_file(stl_key, tmp.name)

        params_dict = parsed.model_dump()
        params_dict["validation"] = report.as_dict()

        run = Run(
            id=run_id,
            user_id=user_id,
            status=RunStatus.queued.value,
            stl_filename=safe_name,
            stl_key=stl_key,
            params_json=json.dumps(params_dict),
        )
        session.add(run)
        session.commit()
    finally:
        Path(tmp.name).unlink(missing_ok=True)

    enqueue(run_id)
    return RunCreated(run_id=run_id, status=RunStatus.queued.value)


@router.get("", response_model=RunList)
def list_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: str = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> RunList:
    total = session.scalar(
        select(func.count()).select_from(Run).where(Run.user_id == user_id)
    ) or 0
    rows = session.scalars(
        select(Run)
        .where(Run.user_id == user_id)
        .order_by(Run.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return RunList(
        items=[r.to_public() for r in rows],
        total=int(total), page=page, page_size=page_size,
    )


@router.get("/{run_id}", response_model=RunOut)
def get_run(
    run_id: str,
    user_id: str = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> RunOut:
    run = _get_owned(session, run_id, user_id)
    return run.to_public()


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run(
    run_id: str,
    user_id: str = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    run = _get_owned(session, run_id, user_id)
    session.delete(run)
    session.commit()
    broker.reset(run_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{run_id}/download/{kind}")
def download_artifact(
    run_id: str,
    kind: str,
    user_id: str = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    run = _get_owned(session, run_id, user_id)
    if run.status != RunStatus.complete.value:
        raise HTTPException(status_code=409, detail="Run is not complete")
    if kind not in _DOWNLOAD_KINDS:
        raise HTTPException(status_code=404, detail="Unknown artefact kind")
    name, media = _DOWNLOAD_KINDS[kind]
    storage = get_storage(settings)
    key = f"runs/{run_id}/{name}"
    try:
        data = storage.read_bytes(key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Artefact not found") from exc
    return Response(
        content=data, media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{run_id}_{name}"'},
    )


@router.websocket("/{run_id}/stream")
async def stream_residuals(websocket: WebSocket, run_id: str) -> None:
    settings = get_settings()
    token = websocket.query_params.get("token")
    try:
        user_from_token_string(token, settings)
    except ValueError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    try:
        async for line in broker.subscribe(run_id):
            await websocket.send_text(line)
        await websocket.close()
    except WebSocketDisconnect:
        return


def _get_owned(session: Session, run_id: str, user_id: str) -> Run:
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.user_id != user_id and user_id != "anonymous":
        raise HTTPException(status_code=403, detail="Not authorised for this run")
    return run
