"""Minimal stdlib HTTP client for the ServiceForge backend (no extra dependencies)."""

from __future__ import annotations

import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
MAX_RESPONSE_BYTES = 1_000_000
MAX_BACKEND_MESSAGE = 300


class BackendError(Exception):
    """A failed backend call.

    kind:
      definitive  - 4xx with an ApiError-shaped body; the backend rejected the request and changed nothing.
      unreachable - nothing was sent (connection refused / name not resolved).
      unknown     - anything else (timeout, reset, 5xx, other 4xx, unreadable or unexpected body); a write
                    may or may not have been applied.
    """

    def __init__(self, kind: str, status: int | None = None, message: str = ""):
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.message = message


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class ServiceForgeClient:
    def __init__(self, base_url: str, timeout: float = 5.0):
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme != "http" or (parsed.hostname or "") not in LOOPBACK_HOSTS:
            raise ValueError(
                "SERVICEFORGE_BASE_URL must be an http URL on localhost, 127.0.0.1 or ::1 "
                f"(got {base_url!r})"
            )
        self.base_url = base_url.rstrip("/")
        self.netloc = parsed.netloc
        self.timeout = timeout
        # No proxy: the backend is local, and a corporate proxy must never see these requests.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)

    def get(self, path: str, query: dict[str, Any] | None = None) -> Any:
        return self._request("GET", path, query, None)

    def post(self, path: str, body: dict[str, Any]) -> Any:
        return self._request("POST", path, None, body)

    def _request(self, method: str, path: str, query: dict[str, Any] | None, body: dict[str, Any] | None) -> Any:
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                status = response.status
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as error:
            raw = error.read(MAX_RESPONSE_BYTES + 1)
            raise self._http_error(error.code, raw) from None
        except urllib.error.URLError as error:
            reason = error.reason
            if isinstance(reason, (ConnectionRefusedError, socket.gaierror)):
                raise BackendError("unreachable", None, "connection refused") from None
            if isinstance(reason, TimeoutError):
                raise BackendError("unknown", None, "timeout") from None
            raise BackendError("unknown", None, "connection error") from None
        except TimeoutError:
            raise BackendError("unknown", None, "timeout") from None
        except (ConnectionError, http.client.HTTPException, OSError):
            raise BackendError("unknown", None, "connection error") from None

        if len(raw) > MAX_RESPONSE_BYTES:
            raise BackendError("unknown", status, "response too large")
        try:
            return json.loads(raw)
        except ValueError:
            raise BackendError("unknown", status, "unreadable response") from None

    @staticmethod
    def _http_error(status: int, raw: bytes) -> BackendError:
        if 400 <= status < 500 and len(raw) <= MAX_RESPONSE_BYTES:
            try:
                body = json.loads(raw)
            except ValueError:
                body = None
            if isinstance(body, dict) and isinstance(body.get("message"), str):
                return BackendError("definitive", status, body["message"][:MAX_BACKEND_MESSAGE])
        return BackendError("unknown", status, f"HTTP {status}")
