from __future__ import annotations

from typing import Any, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EnviroHttpPayload(BaseModel):
    """Pimoroni Enviro custom HTTP endpoint payload (PIM638 Enviro Indoor, etc.)."""

    model_config = ConfigDict(extra="allow")

    nickname: str = "unknown"
    model: str = "indoor"
    uid: str = "unknown"
    timestamp: str
    readings: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _normalize_payload(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        data = dict(value)

        # Some clients nest the Enviro payload under "data" / "reading" / "payload".
        for wrapper in ("data", "reading", "payload", "message"):
            nested = data.get(wrapper)
            if isinstance(nested, dict) and (
                "timestamp" in nested or "readings" in nested or "nickname" in nested
            ):
                data = {**data, **nested}
                break

        readings = data.get("readings")
        if not isinstance(readings, dict):
            readings = {}
            for key in (
                "temperature",
                "humidity",
                "pressure",
                "gas_resistance",
                "aqi",
                "luminance",
                "color_temperature",
                "voltage",
            ):
                if key in data:
                    readings[key] = data[key]
            data["readings"] = readings
        return data

    @field_validator("nickname", "model", "uid", mode="before")
    @classmethod
    def _coerce_str(cls, value: Any) -> str:
        if value is None or value == "":
            return "unknown"
        return str(value)

    @field_validator("timestamp", mode="before")
    @classmethod
    def _coerce_timestamp(cls, value: Any) -> str:
        if value is None:
            raise ValueError("timestamp is required")
        text = str(value).strip()
        if not text:
            raise ValueError("timestamp is required")
        # Normalize common variants to ISO-ish UTC strings.
        if text.endswith("+00:00"):
            text = text[:-6] + "Z"
        return text

    @field_validator("readings", mode="before")
    @classmethod
    def _coerce_readings(cls, value: Any) -> dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return value
        raise ValueError("readings must be an object")


INDOOR_READING_KEYS = (
    "temperature",
    "humidity",
    "pressure",
    "gas_resistance",
    "aqi",
    "luminance",
    "color_temperature",
    "voltage",
)

ENVIRO_INDOOR_CSV_COLUMNS = (
    "timestamp",
    "nickname",
    "model",
    "uid",
    "source",
    *INDOOR_READING_KEYS,
)

INDOOR_METRIC_LABELS = {
    "temperature": ("Temp", "°C"),
    "humidity": ("Hum", "%"),
    "pressure": ("Press", "hPa"),
    "gas_resistance": ("Gas", "Ω"),
    "aqi": ("AQI", "%"),
    "luminance": ("Lux", "lx"),
    "color_temperature": ("Color", "K"),
    "voltage": ("Volt", "V"),
}

INDOOR_METRIC_TIPS = {
    "temperature": "Ambient temperature from the Enviro Indoor BME688 (°C).",
    "humidity": "Relative humidity from the Enviro Indoor BME688 (%).",
    "pressure": "Barometric pressure from the Enviro Indoor BME688 (hPa).",
    "gas_resistance": "BME688 gas resistance in ohms (air-quality related).",
    "aqi": "Air quality index estimate as a percentage.",
    "luminance": "Ambient luminance from the BH1745 (lux).",
    "color_temperature": "Light color temperature from the BH1745 (kelvin).",
    "voltage": "Board supply voltage (V).",
}

INDOOR_METRIC_COLORS = {
    "temperature": "#3ecf8e",
    "humidity": "#57c4e5",
    "pressure": "#6aa8ff",
    "gas_resistance": "#ef8354",
    "aqi": "#b8c480",
    "luminance": "#f0a202",
    "color_temperature": "#c792ea",
    "voltage": "#82aaff",
}


def summarize_readings(readings: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in INDOOR_READING_KEYS:
        if key in readings and readings[key] is not None:
            parts.append(f"{key}={readings[key]}")
    return ", ".join(parts) if parts else "(no readings)"
