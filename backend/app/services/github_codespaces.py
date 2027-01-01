"""Server-side GitHub Codespaces lifecycle integration."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.core.config import settings

GITHUB_API_BASE = "https://api.github.com"


def _github_request(method: str, path: str) -> tuple[int, dict]:
    request = Request(
        f"{GITHUB_API_BASE}{path}",
        data=b"{}" if method == "POST" else None,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": (
                f"Bearer {settings.github_codespaces_token}"
            ),
            "X-GitHub-Api-Version": settings.github_api_version,
            "Content-Type": "application/json",
            "User-Agent": "BrainTumor-Segmentation-Codespaces-Recovery",
        },
    )

    try:
        with urlopen(request, timeout=10) as response:
            raw = response.read()
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            return response.status, payload

    except HTTPError as error:
        # Do not expose GitHub response bodies or credentials.
        raise RuntimeError(
            f"GitHub API menolak permintaan (HTTP {error.code})."
        ) from None

    except (URLError, TimeoutError, OSError):
        raise RuntimeError(
            "GitHub API tidak dapat dijangkau atau timeout."
        ) from None


def recover_codespace() -> dict:
    """Start only the configured Codespace, and only when Shutdown."""

    if (
        not settings.github_codespaces_token
        or not settings.github_codespace_name
    ):
        return {
            "configured": False,
            "status": "not_configured",
            "message": (
                "GitHub Codespaces recovery belum dikonfigurasi."
            ),
        }

    name = quote(settings.github_codespace_name, safe="")
    path = f"/user/codespaces/{name}"

    try:
        _, details = _github_request("GET", path)
        state = str(details.get("state", "unknown"))

        if state == "Shutdown":
            _github_request("POST", f"{path}/start")
            return {
                "configured": True,
                "status": "starting",
                "codespace_state": state,
                "message": (
                    "Permintaan start Codespace berhasil dikirim."
                ),
            }

        if state in {"Available", "Running"}:
            return {
                "configured": True,
                "status": "active",
                "codespace_state": state,
                "message": (
                    "Codespace aktif. Watchdog menangani proses worker."
                ),
            }

        if state in {"Starting", "Queued", "Provisioning"}:
            return {
                "configured": True,
                "status": "starting",
                "codespace_state": state,
                "message": "Codespace sedang dalam proses startup.",
            }

        return {
            "configured": True,
            "status": "not_started",
            "codespace_state": state,
            "message": (
                "Status Codespace tidak memerlukan start otomatis."
            ),
        }

    except RuntimeError as error:
        message = str(error)

        if "HTTP 401" in message:
            reason = "github_token_invalid"
        elif "HTTP 403" in message:
            reason = "github_permission_denied"
        elif "HTTP 404" in message:
            reason = "codespace_not_found"
        elif "HTTP 429" in message:
            reason = "github_rate_limited"
        else:
            reason = "github_api_unavailable"

        return {
            "configured": True,
            "status": "error",
            "reason": reason,
            "message": message,
        }
