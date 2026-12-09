import socket
import unittest

from serviceforge_dispatch_mcp.client import BackendError, ServiceForgeClient

from .stub_backend import StubBackend


def _closed_port_url() -> str:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return f"http://127.0.0.1:{port}"


class ClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = StubBackend()
        self.client = ServiceForgeClient(self.backend.start(), timeout=0.4)

    def tearDown(self) -> None:
        self.backend.stop()

    def test_rejects_non_loopback_or_non_http_base_urls(self) -> None:
        for url in ("http://example.com:8080", "https://localhost:8080", "http://10.0.0.5:8080", "ftp://localhost"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    ServiceForgeClient(url)

    def test_returns_parsed_json_on_success(self) -> None:
        self.backend.route("GET", "/api/parts", body=[{"id": 1}])
        self.assertEqual([{"id": 1}], self.client.get("/api/parts"))

    def test_4xx_with_api_error_body_is_definitive(self) -> None:
        self.backend.route("GET", "/api/parts/9", status=404, body={"message": "No part with id 9"})
        with self.assertRaises(BackendError) as caught:
            self.client.get("/api/parts/9")
        self.assertEqual(("definitive", 404, "No part with id 9"),
                         (caught.exception.kind, caught.exception.status, caught.exception.message))

    def test_4xx_without_api_error_shape_is_unknown(self) -> None:
        self.backend.route("GET", "/x", status=404, raw=b"<html>Not Found</html>")
        with self.assertRaises(BackendError) as caught:
            self.client.get("/x")
        self.assertEqual("unknown", caught.exception.kind)

    def test_5xx_is_unknown(self) -> None:
        self.backend.route("GET", "/x", status=500, body={"message": "boom"})
        with self.assertRaises(BackendError) as caught:
            self.client.get("/x")
        self.assertEqual(("unknown", 500), (caught.exception.kind, caught.exception.status))

    def test_unreadable_success_body_is_unknown(self) -> None:
        self.backend.route("GET", "/x", raw=b"not json")
        with self.assertRaises(BackendError) as caught:
            self.client.get("/x")
        self.assertEqual(("unknown", "unreadable response"), (caught.exception.kind, caught.exception.message))

    def test_slow_backend_times_out_instead_of_hanging(self) -> None:
        self.backend.route("GET", "/slow", body={}, delay=2.0)
        with self.assertRaises(BackendError) as caught:
            self.client.get("/slow")
        self.assertEqual(("unknown", "timeout"), (caught.exception.kind, caught.exception.message))

    def test_connection_refused_is_unreachable(self) -> None:
        # Windows reports a refused localhost connection after ~2 s, so give it the production timeout.
        client = ServiceForgeClient(_closed_port_url(), timeout=5.0)
        with self.assertRaises(BackendError) as caught:
            client.get("/api/parts")
        self.assertEqual("unreachable", caught.exception.kind)

    def test_post_sends_json_body(self) -> None:
        self.backend.route("POST", "/api/jobs/2/reservations", status=201, body={"id": 1})
        self.client.post("/api/jobs/2/reservations", {"partId": 4, "quantity": 1})
        method, path, body = self.backend.requests[0]
        self.assertEqual(("POST", "/api/jobs/2/reservations"), (method, path))
        self.assertEqual(b'{"partId": 4, "quantity": 1}', body)


if __name__ == "__main__":
    unittest.main()
