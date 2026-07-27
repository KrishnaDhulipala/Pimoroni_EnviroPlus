from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class EnviroHttpPayload(BaseModel):
    """Pimoroni Enviro custom HTTP endpoint payload (PIM638 Enviro Indoor, etc.)."""

    model_config = ConfigDict(extra="allow")

    nickname: str
    model: str
    uid: str
    timestamp: str
    readings: dict[str, Any] = Field(default_factory=dict)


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
