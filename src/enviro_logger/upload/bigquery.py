from __future__ import annotations

import logging
from typing import Optional

from enviro_logger.models import SensorReading


class BigQueryUploader:
    """Stub for future periodic CSV uploads to BigQuery.

    Intentionally unimplemented in this phase per project spec.
    """

    def __init__(self) -> None:
        self._logger = logging.getLogger("enviro.app")
        self._enabled = False

    def upload_pending(self) -> None:
        if not self._enabled:
            self._logger.debug("BigQuery upload skipped (deferred / stub)")
            return
        raise NotImplementedError("BigQuery upload is not configured yet")

    def record_for_upload(self, reading: SensorReading) -> None:
        """Placeholder hook called after each successful CSV write."""
        return None
