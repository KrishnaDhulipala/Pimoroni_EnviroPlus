from __future__ import annotations

from subprocess import PIPE, Popen
from typing import List

from enviro_logger.config import TemperatureConfig


class TemperatureCompensator:
    """Compensate BME280 temperature using CPU temperature (Pimoroni combined.py)."""

    def __init__(self, config: TemperatureConfig) -> None:
        self._factor = config.compensation_factor
        samples = max(1, config.cpu_temp_samples)
        initial = self.read_cpu_temperature()
        self._cpu_temps: List[float] = [initial] * samples

    @staticmethod
    def read_cpu_temperature() -> float:
        process = Popen(
            ["vcgencmd", "measure_temp"],
            stdout=PIPE,
            universal_newlines=True,
        )
        output, _error = process.communicate()
        return float(output[output.index("=") + 1 : output.rindex("'")])

    def compensate(self, raw_temp: float) -> float:
        cpu_temp = self.read_cpu_temperature()
        self._cpu_temps = self._cpu_temps[1:] + [cpu_temp]
        avg_cpu_temp = sum(self._cpu_temps) / float(len(self._cpu_temps))
        return raw_temp - ((avg_cpu_temp - raw_temp) / self._factor)
