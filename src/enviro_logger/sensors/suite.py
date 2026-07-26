from __future__ import annotations

from bme280 import BME280
from enviroplus import gas

from enviro_logger.config import AppConfig, utc_now
from enviro_logger.models import SensorReading
from enviro_logger.sensors.temperature import TemperatureCompensator

try:
    # Transitional fix for breaking change in LTR559
    from ltr559 import LTR559

    ltr559 = LTR559()
except ImportError:
    import ltr559


class SensorSuite:
    """Read Enviro+ onboard sensors (no PMS5003)."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._bme280 = BME280()
        self._compensator = TemperatureCompensator(config.temperature)

    def get_proximity(self) -> float:
        return float(ltr559.get_proximity())

    def read(self) -> SensorReading:
        proximity = self.get_proximity()
        raw_temp = float(self._bme280.get_temperature())
        temperature_c = self._compensator.compensate(raw_temp)
        pressure_hpa = float(self._bme280.get_pressure())
        humidity_pct = float(self._bme280.get_humidity())

        if proximity < 10:
            light_lux = float(ltr559.get_lux())
        else:
            light_lux = 1.0

        gas_data = gas.read_all()
        return SensorReading(
            timestamp=utc_now().replace(second=0, microsecond=0),
            device_id=self._config.device_id,
            location=self._config.location,
            temperature_c=temperature_c,
            pressure_hpa=pressure_hpa,
            humidity_pct=humidity_pct,
            light_lux=light_lux,
            oxidised_kohm=float(gas_data.oxidising) / 1000.0,
            reduced_kohm=float(gas_data.reducing) / 1000.0,
            nh3_kohm=float(gas_data.nh3) / 1000.0,
            proximity=proximity,
        )
