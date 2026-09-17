from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Optional


METRIC_FIELDS = (
    "temperature_c",
    "pressure_hpa",
    "humidity_pct",
    "light_lux",
    "oxidised_kohm",
    "reduced_kohm",
    "nh3_kohm",
)

METRIC_LABELS = {
    "temperature_c": ("Temp", "°C"),
    "pressure_hpa": ("Press", "hPa"),
    "humidity_pct": ("Hum", "%"),
    "light_lux": ("Light", "Lux"),
    "oxidised_kohm": ("Ox", "kΩ"),
    "reduced_kohm": ("Red", "kΩ"),
    "nh3_kohm": ("NH3", "kΩ"),
}

METRIC_TIPS = {
    "temperature_c": "Compensated ambient temperature from the BME280 (CPU heat adjusted).",
    "pressure_hpa": "Barometric pressure from the BME280, in hectopascals.",
    "humidity_pct": "Relative humidity from the BME280, as a percentage.",
    "light_lux": "Ambient light level from the LTR559, in lux.",
    "oxidised_kohm": "Oxidising gas reading (approx. NO2-related) as sensor resistance in kΩ.",
    "reduced_kohm": "Reducing gas reading (approx. CO-related) as sensor resistance in kΩ.",
    "nh3_kohm": "Ammonia-related gas reading as sensor resistance in kΩ.",
}

METRIC_DEFINITIONS = {
    "temperature_c": {
        "name": "Temperature",
        "short": "Temp",
        "unit": "°C (toggleable to °F on the monitor)",
        "sensor": "BME280",
        "csv_column": "temperature_c",
        "definition": (
            "Ambient air temperature after Raspberry Pi CPU heat compensation "
            "(legacy Pimoroni factor 2.25). Logged in Celsius; the dashboard can display Fahrenheit."
        ),
    },
    "pressure_hpa": {
        "name": "Pressure",
        "short": "Press",
        "unit": "hPa",
        "sensor": "BME280",
        "csv_column": "pressure_hpa",
        "definition": (
            "Barometric (atmospheric) pressure in hectopascals. Useful for weather trend "
            "context; each chart uses its own scale so pressure does not squash other metrics."
        ),
    },
    "humidity_pct": {
        "name": "Humidity",
        "short": "Hum",
        "unit": "%",
        "sensor": "BME280",
        "csv_column": "humidity_pct",
        "definition": (
            "Relative humidity as a percentage of moisture in the air versus saturation "
            "at the current temperature."
        ),
    },
    "light_lux": {
        "name": "Light",
        "short": "Light",
        "unit": "Lux",
        "sensor": "LTR559",
        "csv_column": "light_lux",
        "definition": (
            "Ambient illuminance in lux. If proximity is high (hand near the sensor) at "
            "sample time, the logger stores 1.0 lux (legacy Enviro+ behaviour)."
        ),
    },
    "oxidised_kohm": {
        "name": "Oxidised",
        "short": "Ox",
        "unit": "kΩ",
        "sensor": "MICS6814",
        "csv_column": "oxidised_kohm",
        "definition": (
            "Oxidising-gas channel resistance in kilo-ohms. Often associated with gases "
            "such as nitrogen dioxide (NO2). Higher/lower resistance is relative; treat as a trend signal, not a calibrated ppm reading."
        ),
    },
    "reduced_kohm": {
        "name": "Reduced",
        "short": "Red",
        "unit": "kΩ",
        "sensor": "MICS6814",
        "csv_column": "reduced_kohm",
        "definition": (
            "Reducing-gas channel resistance in kilo-ohms. Often associated with gases "
            "such as carbon monoxide (CO). Use for relative changes over time, not absolute concentration."
        ),
    },
    "nh3_kohm": {
        "name": "NH3",
        "short": "NH3",
        "unit": "kΩ",
        "sensor": "MICS6814",
        "csv_column": "nh3_kohm",
        "definition": (
            "Ammonia-related gas channel resistance in kilo-ohms. Relative trend indicator; "
            "not a calibrated ammonia concentration."
        ),
    },
}

UI_DEFINITIONS = [
    {
        "name": "All layout",
        "definition": "Shows every metric as its own chart in a grid. Each chart has an independent Y-axis scale.",
    },
    {
        "name": "Accordion layout",
        "definition": "Shows one expanded metric chart at a time. Click a metric header to switch.",
    },
    {
        "name": "60 min window",
        "definition": "Charts samples from the last 60 minutes (one point per logged minute).",
    },
    {
        "name": "24 hour window",
        "definition": "Charts samples from the last 24 hours (one point per logged minute).",
    },
    {
        "name": "Daily window",
        "definition": "Charts one UTC calendar day (YYYY-MM-DD). Minute samples for the selected day.",
    },
    {
        "name": "Weekly window",
        "definition": "Charts a selectable UTC date range (up to 31 days). Points are hourly means for readability.",
    },
    {
        "name": "°C / °F",
        "definition": "Display-only temperature unit toggle. CSV and API values remain in Celsius (`temperature_c`).",
    },
    {
        "name": "Timestamp",
        "definition": "All logged times are UTC in ISO-8601 form (YYYY-MM-DDTHH:MM:SSZ).",
    },
    {
        "name": "device_id / location",
        "definition": "Metadata from config.yaml identifying this Pi (`Rasp4Env+`) and placement (`Living Room`).",
    },
]

CSV_COLUMNS = (
    "timestamp",
    "device_id",
    "location",
    *METRIC_FIELDS,
)


@dataclass
class SensorReading:
    timestamp: datetime
    device_id: str
    location: str
    temperature_c: float
    pressure_hpa: float
    humidity_pct: float
    light_lux: float
    oxidised_kohm: float
    reduced_kohm: float
    nh3_kohm: float
    proximity: Optional[float] = None

    def to_csv_row(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "device_id": self.device_id,
            "location": self.location,
            "temperature_c": f"{self.temperature_c:.3f}",
            "pressure_hpa": f"{self.pressure_hpa:.3f}",
            "humidity_pct": f"{self.humidity_pct:.3f}",
            "light_lux": f"{self.light_lux:.3f}",
            "oxidised_kohm": f"{self.oxidised_kohm:.3f}",
            "reduced_kohm": f"{self.reduced_kohm:.3f}",
            "nh3_kohm": f"{self.nh3_kohm:.3f}",
        }

    def to_api_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["timestamp"] = self.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ")
        return payload

    def metric_value(self, field: str) -> float:
        return float(getattr(self, field))
