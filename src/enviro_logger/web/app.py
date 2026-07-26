from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from enviro_logger.config import AppConfig
from enviro_logger.datastore import DataStore
from enviro_logger.models import (
    METRIC_DEFINITIONS,
    METRIC_FIELDS,
    METRIC_LABELS,
    METRIC_TIPS,
    UI_DEFINITIONS,
)


def create_web_app(config: AppConfig, store: DataStore) -> FastAPI:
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
    metric_definitions = [
        {"key": key, **METRIC_DEFINITIONS[key]}
        for key in METRIC_FIELDS
        if key in METRIC_DEFINITIONS
    ]

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request) -> HTMLResponse:
        # Starlette >=1.0: TemplateResponse(request, name, context)
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "device_id": config.device_id,
                "location": config.location,
                "metric_labels": METRIC_LABELS,
                "metrics": metrics,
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

    @app.get("/api/latest")
    async def api_latest() -> dict:
        latest = store.get_latest()
        if latest is None:
            return {"latest": None, "version": store.get_version()}
        return {"latest": latest.to_api_dict(), "version": store.get_version()}

    @app.get("/api/history")
    async def api_history(
        window: str = Query("60m", pattern="^(60m|24h)$"),
    ) -> dict:
        try:
            return store.history(window)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/health")
    async def api_health() -> dict:
        return {
            "status": "ok",
            "device_id": config.device_id,
            "version": store.get_version(),
        }

    return app
