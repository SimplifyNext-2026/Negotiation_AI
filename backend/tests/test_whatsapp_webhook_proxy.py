import json
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from scripts.whatsapp_webhook_proxy import create_server


class CapturingUpstreamHandler(BaseHTTPRequestHandler):
    requests: list[dict] = []

    def do_GET(self) -> None:
        self.requests.append({"method": "GET", "path": self.path})
        body = b"verification-challenge"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("X-Upstream-Test", "forwarded")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.requests.append(
            {
                "method": "POST",
                "path": self.path,
                "body": body,
                "signature": self.headers.get("X-Hub-Signature-256"),
                "content_type": self.headers.get("Content-Type"),
            }
        )
        response = json.dumps({"status": "processed"}).encode("utf-8")
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, format: str, *args: object) -> None:
        return


@contextmanager
def running_proxy():
    CapturingUpstreamHandler.requests = []
    upstream = ThreadingHTTPServer(
        ("127.0.0.1", 0), CapturingUpstreamHandler
    )
    proxy = create_server(
        listen_port=0,
        upstream_port=upstream.server_address[1],
    )
    upstream_thread = Thread(target=upstream.serve_forever, daemon=True)
    proxy_thread = Thread(target=proxy.serve_forever, daemon=True)
    upstream_thread.start()
    proxy_thread.start()
    try:
        yield proxy.server_address[1]
    finally:
        proxy.shutdown()
        upstream.shutdown()
        proxy.server_close()
        upstream.server_close()
        proxy_thread.join(timeout=2)
        upstream_thread.join(timeout=2)


def request(port: int, method: str, path: str, body=None, headers=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def test_forwards_verification_get_with_original_query() -> None:
    with running_proxy() as port:
        status, headers, body = request(
            port,
            "GET",
            "/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=placeholder&hub.challenge=test",
        )

    assert status == 200
    assert body == b"verification-challenge"
    assert headers["X-Upstream-Test"] == "forwarded"
    assert CapturingUpstreamHandler.requests == [
        {
            "method": "GET",
            "path": "/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=placeholder&hub.challenge=test",
        }
    ]


def test_forwards_signed_post_body_and_required_headers_exactly(capsys) -> None:
    raw_body = b'{"object":"whatsapp_business_account","entry":[]}'
    with running_proxy() as port:
        status, headers, body = request(
            port,
            "POST",
            "/webhooks/whatsapp",
            body=raw_body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": "sha256=synthetic-test-signature",
            },
        )

    assert status == 202
    assert headers["Content-Type"] == "application/json"
    assert body == b'{"status": "processed"}'
    assert CapturingUpstreamHandler.requests == [
        {
            "method": "POST",
            "path": "/webhooks/whatsapp",
            "body": raw_body,
            "signature": "sha256=synthetic-test-signature",
            "content_type": "application/json",
        }
    ]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_rejects_non_webhook_path_without_contacting_upstream() -> None:
    with running_proxy() as port:
        api_status, _, _ = request(port, "GET", "/api/outreach/start")
        trailing_slash_status, _, _ = request(
            port, "GET", "/webhooks/whatsapp/"
        )

    assert api_status == 404
    assert trailing_slash_status == 404
    assert CapturingUpstreamHandler.requests == []


def test_rejects_other_methods_without_contacting_upstream() -> None:
    with running_proxy() as port:
        status, headers, _ = request(port, "PUT", "/webhooks/whatsapp")

    assert status == 405
    assert headers["Allow"] == "GET, POST"
    assert CapturingUpstreamHandler.requests == []
