import ipaddress

from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from app.core.config import settings


class InMemoryRateLimiter:
    """
    Rate limiter per IP dan endpoint.

    Penyimpanan berada di memori proses.
    Untuk deployment multi-worker atau multi-instance,
    gunakan Redis atau penyimpanan terdistribusi.
    """

    def __init__(self):
        self._events = defaultdict(deque)
        self._lock = Lock()

    def is_allowed(
        self,
        key: str,
        limit: int,
        window_seconds: int = 60,
    ) -> bool:
        now = monotonic()
        cutoff = now - window_seconds

        with self._lock:
            events = self._events[key]

            while events and events[0] <= cutoff:
                events.popleft()

            if len(events) >= limit:
                return False

            events.append(now)

            if len(self._events) > 10000:
                expired_keys = [
                    item_key
                    for item_key, values in self._events.items()
                    if not values or values[-1] <= cutoff
                ]

                for item_key in expired_keys[:2000]:
                    self._events.pop(item_key, None)

            return True


rate_limiter = InMemoryRateLimiter()


def normalize_ip_address(value: str | None) -> str | None:
    """
    Validate a single IPv4 or IPv6 address.

    Reject:
    - Missing values
    - Comma-separated IP chains
    - Hostnames
    - IP addresses with ports
    - IPv6 zone identifiers
    """

    if not value or not isinstance(value, str):
        return None

    candidate = value.strip()

    if (
        not candidate
        or len(candidate) > 64
        or "," in candidate
        or "%" in candidate
    ):
        return None

    try:
        return ipaddress.ip_address(candidate).compressed
    except ValueError:
        return None


def get_client_identifier(request: Request) -> str | None:
    """Return a validated client IP from the configured platform source.

    Vercel documents x-vercel-forwarded-for as the public client IP and
    x-vercel-id as a Vercel request marker. This mode is intended for a
    request that reaches the Vercel deployment directly (the Cloudflare
    Pages frontend calls the Vercel API from the browser). It does not trust
    CF-Connecting-IP because Pages hosting alone is not an API reverse proxy.

    Forwarded headers are never used in local mode. A missing or malformed
    platform header fails closed for endpoints protected by IP rate limits.
    """
    source = (
        str(getattr(settings, "client_ip_source", "local"))
        .strip()
        .lower()
    )

    if source == "local":
        if request.client:
            return (
                normalize_ip_address(request.client.host)
                or "unknown"
            )
        return "unknown"

    if source == "vercel":
        if not bool(
            getattr(settings, "trusted_proxy_headers", False)
        ):
            return None
        # x-vercel-id is a platform-added marker. Do not accept a
        # forwarded address alone when the deployment is configured for
        # Vercel mode.
        if not request.headers.get("x-vercel-id"):
            return None
        return normalize_ip_address(
            request.headers.get("x-vercel-forwarded-for")
        )

    header_by_source = {
        "render": "cf-connecting-ip",
        "railway": "x-real-ip",
        "northflank": "x-envoy-external-address",
    }
    header_name = header_by_source.get(source)
    if not header_name:
        return None
    return normalize_ip_address(request.headers.get(header_name))


def get_rate_limit(path: str) -> tuple[int, int] | None:
    limits = {
        "/api/auth/login": (8, 60),
        "/api/auth/register": (5, 60),
        "/api/mri/upload": (10, 60),
    }

    return limits.get(path)


def apply_security_headers(response: Response) -> Response:
    if not settings.security_headers_enabled:
        return response

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    response.headers["Cross-Origin-Resource-Policy"] = "same-site"

    if settings.environment == "production":
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; "
            "frame-ancestors 'none'; "
            "base-uri 'none'; "
            "form-action 'self'"
        )

    return response


async def security_middleware(request: Request, call_next):
    content_length = request.headers.get("content-length")

    if content_length:
        try:
            body_size = int(content_length)
        except ValueError:
            response = JSONResponse(
                status_code=400,
                content={
                    "detail": "Invalid Content-Length header."
                },
            )
            return apply_security_headers(response)

        if body_size < 0:
            response = JSONResponse(
                status_code=400,
                content={
                    "detail": "Invalid request body size."
                },
            )
            return apply_security_headers(response)

        if body_size > settings.max_request_body_bytes:
            response = JSONResponse(
                status_code=413,
                content={
                    "detail": "Request body is too large."
                },
            )
            return apply_security_headers(response)

    limit_config = get_rate_limit(request.url.path)

    if limit_config:
        client_id = get_client_identifier(request)

        if client_id is None:
            response = JSONResponse(
                status_code=503,
                content={
                    "detail": (
                        "Client IP could not be verified "
                        "by the configured proxy."
                    )
                },
                headers={
                    "Cache-Control": "no-store",
                },
            )
            return apply_security_headers(response)

        limit, window = limit_config
        key = f"{client_id}:{request.url.path}"

        if not rate_limiter.is_allowed(
            key=key,
            limit=limit,
            window_seconds=window,
        ):
            response = JSONResponse(
                status_code=429,
                content={
                    "detail": (
                        "Too many requests. Please try again later."
                    )
                },
                headers={
                    "Retry-After": str(window),
                },
            )
            return apply_security_headers(response)

    response = await call_next(request)

    return apply_security_headers(response)
