from __future__ import annotations

import colorsys
import logging
import time
from typing import Dict, List, Optional

import st7735
from fonts.ttf import RobotoMedium as UserFont
from PIL import Image, ImageDraw, ImageFont

from enviro_logger.config import AppConfig
from enviro_logger.models import METRIC_FIELDS, METRIC_LABELS, SensorReading


class LcdDisplay:
    """Proximity-cycled single-metric LCD view with sparkline."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        lcd = config.display.lcd
        self._st7735 = st7735.ST7735(
            port=lcd.port,
            cs=lcd.cs,
            dc=lcd.dc,
            backlight=lcd.backlight,
            rotation=lcd.rotation,
            spi_speed_hz=lcd.spi_speed_hz,
        )
        self._st7735.begin()
        self._width = self._st7735.width
        self._height = self._st7735.height
        self._img = Image.new("RGB", (self._width, self._height), color=(0, 0, 0))
        self._draw = ImageDraw.Draw(self._img)
        self._font = ImageFont.truetype(UserFont, 20)
        self._top_pos = 25
        self._metrics = list(METRIC_FIELDS)
        self._mode = 0
        self._last_page = 0.0
        self._history: Dict[str, List[float]] = {
            metric: [0.0] * self._width for metric in self._metrics
        }
        self._latest: Optional[SensorReading] = None
        self._logger = logging.getLogger("enviro.app")

    def update_reading(self, reading: SensorReading) -> None:
        self._latest = reading
        for metric in self._metrics:
            value = reading.metric_value(metric)
            self._history[metric] = self._history[metric][1:] + [value]

    def handle_proximity(self, proximity: float) -> None:
        threshold = self._config.display.proximity_threshold
        debounce = self._config.display.proximity_debounce_seconds
        now = time.time()
        if proximity > threshold and now - self._last_page > debounce:
            self._mode = (self._mode + 1) % len(self._metrics)
            self._last_page = now
            self._logger.info("LCD mode -> %s", self._metrics[self._mode])

    def render(self) -> None:
        if self._latest is None:
            self._draw.rectangle((0, 0, self._width, self._height), (0, 0, 0))
            self._draw.text((2, 2), "Waiting...", font=self._font, fill=(255, 255, 255))
            self._st7735.display(self._img)
            return

        metric = self._metrics[self._mode]
        data = self._latest.metric_value(metric)
        label, unit = METRIC_LABELS[metric]
        values = self._history[metric]
        vmin = min(values)
        vmax = max(values)
        colours = [(v - vmin + 1) / (vmax - vmin + 1) for v in values]

        message = f"{label}: {data:.1f} {unit}"
        self._draw.rectangle((0, 0, self._width, self._height), (255, 255, 255))
        for index, colour_factor in enumerate(colours):
            colour = (1.0 - colour_factor) * 0.6
            red, green, blue = [
                int(channel * 255.0) for channel in colorsys.hsv_to_rgb(colour, 1.0, 1.0)
            ]
            self._draw.rectangle(
                (index, self._top_pos, index + 1, self._height),
                (red, green, blue),
            )
            line_y = (
                self._height
                - (self._top_pos + (colour_factor * (self._height - self._top_pos)))
                + self._top_pos
            )
            self._draw.rectangle((index, line_y, index + 1, line_y + 1), (0, 0, 0))
        self._draw.text((0, 0), message, font=self._font, fill=(0, 0, 0))
        self._st7735.display(self._img)
