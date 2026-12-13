
import math

from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from urllib.parse import urlsplit


class MonitoringService:
    """
    In-memory application monitoring service.

    Tracks:
    - Total HTTP requests
    - Successful HTTP requests (2xx and 3xx)
    - Failed HTTP requests (4xx and 5xx)
    - Inference requests
    - Request processing duration
    - Recent application errors

    This service is process-local.
    Use centralized monitoring for multi-worker deployments.
    """

    def __init__(self, max_errors: int = 100):
        if max_errors < 1:
            raise ValueError("max_errors minimal 1.")

        self._lock = Lock()

        self._total_requests = 0
        self._successful_requests = 0
        self._failed_requests = 0
        self._inference_requests = 0

        self._total_duration_ms = 0.0
        self._last_request_at: datetime | None = None

        self._errors: deque[dict[str, Any]] = deque(
            maxlen=max_errors
        )

    @staticmethod
    def _sanitize_path(path: str | None) -> str | None:
        """
        Keep only the URL path.

        Query strings and fragments are intentionally excluded
        to prevent accidental storage of sensitive parameters.
        """

        if not path:
            return None

        try:
            parsed = urlsplit(path)
            clean_path = parsed.path
        except (TypeError, ValueError):
            return None

        if not clean_path.startswith("/"):
            return None

        return clean_path[:512]

    @staticmethod
    def _valid_duration(duration_ms: float) -> float:
        try:
            value = float(duration_ms)
        except (TypeError, ValueError, OverflowError):
            return 0.0

        if not math.isfinite(value) or value < 0:
            return 0.0

        return value

    def record_request(
        self,
        method: str,
        path: str,
        status_code: int,
        duration_ms: float,
    ) -> None:
        now = datetime.now(timezone.utc)

        safe_path = self._sanitize_path(path)
        safe_method = str(method).upper()[:16]
        safe_duration = self._valid_duration(duration_ms)

        try:
            status = int(status_code)
        except (TypeError, ValueError, OverflowError):
            status = 500

        is_failed = status >= 400

        with self._lock:
            self._total_requests += 1
            self._total_duration_ms += safe_duration
            self._last_request_at = now

            if is_failed:
                self._failed_requests += 1

                if status >= 500:
                    self._errors.appendleft({
                        "timestamp": now.isoformat(),
                        "method": safe_method,
                        "path": safe_path,
                        "status_code": status,
                        "duration_ms": round(
                            safe_duration,
                            2,
                        ),
                    })
            else:
                self._successful_requests += 1

            if (
                safe_method == "POST"
                and safe_path is not None
                and (
                    safe_path.startswith(
                        "/api/ai/inference/"
                    )
                    or safe_path.startswith(
                        "/api/ai/compare/"
                    )
                )
            ):
                self._inference_requests += 1

    def record_error(
        self,
        message: str,
        path: str | None = None,
        method: str | None = None,
        status_code: int | None = None,
    ) -> None:
        now = datetime.now(timezone.utc)

        safe_path = self._sanitize_path(path)
        safe_method = (
            str(method).upper()[:16]
            if method
            else None
        )

        safe_message = str(message)[:500]

        try:
            safe_status = (
                int(status_code)
                if status_code is not None
                else None
            )
        except (TypeError, ValueError, OverflowError):
            safe_status = None

        with self._lock:
            self._errors.appendleft({
                "timestamp": now.isoformat(),
                "message": safe_message,
                "path": safe_path,
                "method": safe_method,
                "status_code": safe_status,
            })

    def get_metrics(self) -> dict[str, Any]:
        with self._lock:
            average_duration = (
                self._total_duration_ms / self._total_requests
                if self._total_requests > 0
                else 0.0
            )

            return {
                "total_requests": self._total_requests,
                "successful_requests": self._successful_requests,
                "failed_requests": self._failed_requests,
                "inference_requests": self._inference_requests,
                "average_duration_ms": round(
                    average_duration,
                    2,
                ),
                "last_request_at": (
                    self._last_request_at.isoformat()
                    if self._last_request_at
                    else None
                ),
                "error_count": len(self._errors),
            }

    def get_errors(
        self,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        try:
            safe_limit = int(limit)
        except (TypeError, ValueError, OverflowError):
            safe_limit = 20

        safe_limit = max(1, min(safe_limit, 100))

        with self._lock:
            return list(self._errors)[:safe_limit]

    def reset(self) -> None:
        with self._lock:
            self._total_requests = 0
            self._successful_requests = 0
            self._failed_requests = 0
            self._inference_requests = 0

            self._total_duration_ms = 0.0
            self._last_request_at = None

            self._errors.clear()


monitoring_service = MonitoringService()
