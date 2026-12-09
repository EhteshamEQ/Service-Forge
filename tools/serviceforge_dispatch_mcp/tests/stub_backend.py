"""Tiny in-process HTTP stub of the ServiceForge backend. Records every request it receives."""

import json
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Optional


@dataclass
class Route:
    status: int = 200
    body: Any = None
    raw: Optional[bytes] = None
    delay: float = 0.0
    handler: Optional[Callable[[bytes], tuple[int, Any]]] = None   # computes (status, body) from the request body


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:  # silence test output
        pass

    def _serve(self, method: str) -> None:
        backend: "StubBackend" = self.server.backend  # type: ignore[attr-defined]
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        backend.record(method, self.path, body)
        path = self.path.split("?", 1)[0]
        route = backend.routes.get((method, path))
        if route is None:
            route = Route(404, {"message": f"No route {path}"})
        if route.delay:
            time.sleep(route.delay)
        status, response_body = route.status, route.body
        if route.handler is not None:
            status, response_body = route.handler(body)
        payload = route.raw if route.raw is not None else json.dumps(response_body).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except OSError:
            pass  # the client gave up (timeout test)

    def do_GET(self) -> None:
        self._serve("GET")

    def do_POST(self) -> None:
        self._serve("POST")


class StubBackend:
    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Route] = {}
        self.requests: list[tuple[str, str, bytes]] = []
        self._lock = threading.Lock()
        self._server: Optional[ThreadingHTTPServer] = None

    def route(self, method: str, path: str, status: int = 200, body: Any = None,
              raw: Optional[bytes] = None, delay: float = 0.0) -> None:
        self.routes[(method, path)] = Route(status, body, raw, delay)

    def route_fn(self, method: str, path: str, handler: Callable[[bytes], tuple[int, Any]]) -> None:
        self.routes[(method, path)] = Route(handler=handler)

    def record(self, method: str, path: str, body: bytes) -> None:
        with self._lock:
            self.requests.append((method, path, body))

    def count(self, method: Optional[str] = None) -> int:
        with self._lock:
            return sum(1 for m, _, _ in self.requests if method is None or m == method)

    def start(self) -> str:
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.daemon_threads = True
        self._server.backend = self  # type: ignore[attr-defined]
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        return self.url

    @property
    def url(self) -> str:
        assert self._server is not None
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
