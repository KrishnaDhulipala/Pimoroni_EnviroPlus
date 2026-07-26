"""Sensor hardware adapters."""

from enviro_logger.sensors.suite import SensorSuite
from enviro_logger.sensors.temperature import TemperatureCompensator

__all__ = ["SensorSuite", "TemperatureCompensator"]
