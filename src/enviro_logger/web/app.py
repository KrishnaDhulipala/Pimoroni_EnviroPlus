from __future__ import annotations

import json
import logging
import secrets
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from enviro_logger.config import AppConfig
from enviro_logger.datastore import DataStore
from enviro_logger.ingest.models import (
    INDOOR_METRIC_LABELS,
    INDOOR_METRIC_TIPS,
    INDOOR_READING_KEYS,
    EnviroHttpPayload,
    summarize_readings,
)
from enviro_logger.ingest.remote_csv import EnviroRemoteCsvLogger
from enviro_logger.models import (
    METRIC_DEFINITIONS,
    METRIC_FIELDS,
    METRIC_LABELS,
    METRIC_TIPS,
    UI_DEFINITIONS,
)


def _flush_loggers() -> None:
    for handler in logging.getLogger().handlers:
        try:
            handler.flush()
        except Exception:
            pass


def _json_safe(value: Any) -> Any:
    """Make FastAPI/Pydantic error payloads JSON-serializable."""
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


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
    error_logger = logging.getLogger("enviro.error")
    ingest_paths = {config.ingest.path.rstrip("/"), config.ingest.path.rstrip("/") + "/"}

    def _require_ingest_auth(
        credentials: Optional[HTTPBasicCredentials] = Depends(security),
    ) -> None:
        auth = config.ingest.basic_auth
        if not auth.enabled:
            return
        if credentials is None:
            logger.warning("HTTP ingest rejected: missing basic auth")
            _flush_loggers()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Basic"},
            )
        user_ok = secrets.compare_digest(credentials.username, auth.username)
        pass_ok = secrets.compare_digest(credentials.password, auth.password)
        if not (user_ok and pass_ok):
            logger.warning(
                "HTTP ingest rejected: invalid basic auth user=%s",
                credentials.username,
            )
            _flush_loggers()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
                headers={"WWW-Authenticate": "Basic"},
            )

    @app.middleware("http")
    async def log_ingest_requests(request: Request, call_next):
        path = request.url.path
        if request.method == "POST" and path.rstrip("/") in {
            p.rstrip("/") for p in ingest_paths
        }:
            client = request.client.host if request.client else "unknown"
            body = await request.body()
            preview = body[:500].decode("utf-8", errors="replace")
            request.state.ingest_body_preview = preview
            logger.info(
                "HTTP ingest received from=%s path=%s bytes=%s content_type=%s body=%s",
                client,
                path,
                len(body),
                request.headers.get("content-type", ""),
                preview,
            )
            _flush_loggers()

            async def receive():
                return {"type": "http.request", "body": body, "more_body": False}

            request = Request(request.scope, receive)
            # Preserve state on the rebuilt request.
            request.state.ingest_body_preview = preview
            response = await call_next(request)
            logger.info(
                "HTTP ingest response status=%s from=%s path=%s",
                response.status_code,
                client,
                path,
            )
            _flush_loggers()
            return response
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        if request.method == "POST" and request.url.path.rstrip("/") in {
            p.rstrip("/") for p in ingest_paths
        }:
            preview = getattr(request.state, "ingest_body_preview", "")
            logger.warning(
                "HTTP ingest validation failed path=%s body=%s errors=%s",
                request.url.path,
                preview,
                exc.errors(),
            )
            _flush_loggers()
        return JSONResponse(
            status_code=422,
            content={"detail": _json_safe(exc.errors())},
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
        window: str = Query("60m", pattern="^(60m|24h|daily|weekly)$"),
        device: str = Query(DataStore.LOCAL_DEVICE_ID),
        start: Optional[str] = Query(None, description="YYYY-MM-DD for daily/weekly"),
        end: Optional[str] = Query(None, description="YYYY-MM-DD for weekly (and daily)"),
    ) -> dict:
        try:
            return store.history(window, device_id=device, start=start, end=end)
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

    def _persist_payload(payload: EnviroHttpPayload) -> Path:
        path = remote_logger.write(payload)
        store.bump_version()
        logger.info(
            "HTTP ingest logged nickname=%s model=%s uid=%s ts=%s csv=%s readings=[%s]",
            payload.nickname,
            payload.model,
            payload.uid,
            payload.timestamp,
            str(path),
            summarize_readings(payload.readings),
        )
        _flush_loggers()
        return path

    if config.ingest.enabled:
        ingest_path = config.ingest.path.rstrip("/") or "/api/enviro/ingest"

        @app.post(ingest_path)
        @app.post(ingest_path + "/")
        async def ingest_enviro(
            request: Request,
            _: None = Depends(_require_ingest_auth),
        ) -> JSONResponse:
            """Accept Pimoroni Enviro custom HTTP uploads (PIM638 Enviro Indoor).

            Parses JSON from the raw body so MicroPython clients still work even
            when Content-Type is missing or set to form-urlencoded.
            """
            raw = await request.body()
            if not raw.strip():
                logger.warning("HTTP ingest rejected: empty body")
                _flush_loggers()
                raise HTTPException(status_code=400, detail="Empty payload")

            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                logger.warning(
                    "HTTP ingest rejected: invalid JSON body=%s error=%s",
                    raw[:500].decode("utf-8", errors="replace"),
                    exc,
                )
                _flush_loggers()
                raise HTTPException(status_code=400, detail="Body must be JSON") from exc

            try:
                if isinstance(data, list):
                    payloads = [EnviroHttpPayload.model_validate(item) for item in data]
                else:
                    payloads = [EnviroHttpPayload.model_validate(data)]
            except ValidationError as exc:
                preview = getattr(request.state, "ingest_body_preview", "")
                logger.warning(
                    "HTTP ingest validation failed path=%s body=%s errors=%s",
                    request.url.path,
                    preview,
                    exc.errors(),
                )
                _flush_loggers()
                raise HTTPException(
                    status_code=422,
                    detail=_json_safe(exc.errors()),
                ) from exc

            if not payloads:
                logger.warning("HTTP ingest rejected: empty payload list")
                _flush_loggers()
                raise HTTPException(status_code=400, detail="Empty payload")

            saved: list[dict[str, Any]] = []
            try:
                for item in payloads:
                    path = _persist_payload(item)
                    saved.append(
                        {
                            "file": path.name,
                            "nickname": item.nickname,
                            "model": item.model,
                            "uid": item.uid,
                            "timestamp": item.timestamp,
                        }
                    )
            except Exception:
                error_logger.exception("Enviro ingest failed while writing CSV")
                _flush_loggers()
                raise HTTPException(status_code=500, detail="Failed to log reading") from None

            logger.info("HTTP ingest accepted count=%s", len(saved))
            _flush_loggers()
            return JSONResponse(
                status_code=status.HTTP_202_ACCEPTED,
                content={
                    "status": "accepted",
                    "count": len(saved),
                    "csv_dir": str(remote_logger.csv_dir),
                    "items": saved,
                },
            )

    return app
