from __future__ import annotations

import logging
import secrets
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from enviro_logger.config import AppConfig
from enviro_logger.datastore import DataStore
from enviro_logger.ingest.models import (
    INDOOR_METRIC_LABELS,
    INDOOR_METRIC_TIPS,
    INDOOR_READING_KEYS,
    EnviroHttpPayload,
)
from enviro_logger.ingest.remote_csv import EnviroRemoteCsvLogger
from enviro_logger.models import (
    METRIC_DEFINITIONS,
    METRIC_FIELDS,
    METRIC_LABELS,
    METRIC_TIPS,
    UI_DEFINITIONS,
)


def create_web_app(
    config: AppConfig,
    store: DataStore,
    remote_logger: Optional[EnviroRemoteCsvLogger] = None,
) -> FastAPI:
    base = Path(__file__).resolve().parent
    templates = Jinja2Templates(directory=str(base / "templates"))
    app = FastAPI(title="Enviro+ Monitor", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=str(base / "static")), name="static")
    metrics = [
        {
            "key": key,
            "label": label,
            "unit": unit,
            "tip": METRIC_TIPS.get(key, label),
            "definition": METRIC_DEFINITIONS.get(key, {}),
        }
        for key, (label, unit) in METRIC_LABELS.items()
    ]
    indoor_metrics = [
        {
            "key": key,
            "label": INDOOR_METRIC_LABELS[key][0],
            "unit": INDOOR_METRIC_LABELS[key][1],
            "tip": INDOOR_METRIC_TIPS.get(key, INDOOR_METRIC_LABELS[key][0]),
        }
        for key in INDOOR_READING_KEYS
    ]
    metric_definitions = [
        {"key": key, **METRIC_DEFINITIONS[key]}
        for key in METRIC_FIELDS
        if key in METRIC_DEFINITIONS
    ]
    remote_logger = remote_logger or EnviroRemoteCsvLogger(config)
    security = HTTPBasic(auto_error=False)
    logger = logging.getLogger("enviro.app")

    def _require_ingest_auth(
        credentials: Optional[HTTPBasicCredentials] = Depends(security),
    ) -> None:
        auth = config.ingest.basic_auth
        if not auth.enabled:
            return
        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Basic"},
            )
        user_ok = secrets.compare_digest(credentials.username, auth.username)
        pass_ok = secrets.compare_digest(credentials.password, auth.password)
        if not (user_ok and pass_ok):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
                headers={"WWW-Authenticate": "Basic"},
            )

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "device_id": config.device_id,
                "location": config.location,
                "metric_labels": METRIC_LABELS,
                "metrics": metrics,
                "indoor_metrics": indoor_metrics,
            },
        )

    @app.get("/definitions", response_class=HTMLResponse)
    async def definitions(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "definitions.html",
            {
                "device_id": config.device_id,
                "location": config.location,
                "metric_definitions": metric_definitions,
                "ui_definitions": UI_DEFINITIONS,
            },
        )

    @app.get("/api/devices")
    async def api_devices() -> dict:
        return {"devices": store.list_devices(), "version": store.get_version()}

    @app.get("/api/latest")
    async def api_latest(
        device: str = Query(DataStore.LOCAL_DEVICE_ID),
    ) -> dict:
        try:
            latest = store.latest_for_device(device)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "device_id": device,
            "metrics": store.metrics_for_device(device),
            "latest": latest,
            "version": store.get_version(),
        }

    @app.get("/api/history")
    async def api_history(
        window: str = Query("60m", pattern="^(60m|24h)$"),
        device: str = Query(DataStore.LOCAL_DEVICE_ID),
    ) -> dict:
        try:
            return store.history(window, device_id=device)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/health")
    async def api_health() -> dict:
        return {
            "status": "ok",
            "device_id": config.device_id,
            "version": store.get_version(),
            "ingest_enabled": config.ingest.enabled,
            "ingest_path": config.ingest.path if config.ingest.enabled else None,
            "devices": len(store.list_devices()),
        }

    if config.ingest.enabled:

        @app.post(config.ingest.path)
        async def ingest_enviro(
            payload: EnviroHttpPayload,
            _: None = Depends(_require_ingest_auth),
        ) -> JSONResponse:
            """Accept Pimoroni Enviro custom HTTP uploads (PIM638 Enviro Indoor)."""
            try:
                path = remote_logger.write(payload)
                store.bump_version()
            except Exception:
                logging.getLogger("enviro.error").exception("Enviro ingest failed")
                raise HTTPException(status_code=500, detail="Failed to log reading") from None
            logger.info(
                "HTTP ingest ok nickname=%s uid=%s ts=%s file=%s",
                payload.nickname,
                payload.uid,
                payload.timestamp,
                path.name,
            )
            return JSONResponse(
                status_code=status.HTTP_202_ACCEPTED,
                content={
                    "status": "accepted",
                    "file": path.name,
                    "nickname": payload.nickname,
                    "model": payload.model,
                    "timestamp": payload.timestamp,
                },
            )

    return app
