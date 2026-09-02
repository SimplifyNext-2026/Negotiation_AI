from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 8001
UPSTREAM_HOST = "127.0.0.1"
UPSTREAM_PORT = 8000
WEBHOOK_PATH = "/webhooks/whatsapp"
MAX_BODY_BYTES = 1_000_000
HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


class WebhookProxyServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        upstream_host: str,
        upstream_port: int,
    ) -> None:
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        super().__init__(server_address, WebhookProxyHandler)


class WebhookProxyHandler(BaseHTTPRequestHandler):
    server_version = "WebhookOnlyProxy"
    sys_version = ""

    def do_GET(self) -> None:
        self._forward("GET", b"")

    def do_POST(self) -> None:
        content_length = self.headers.get("Content-Length")
        try:
            length = int(content_length or "0")
        except ValueError:
            self._respond(400, b"Invalid request\n")
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._respond(413, b"Request body is too large\n")
            return
        self._forward("POST", self.rfile.read(length))

    def do_HEAD(self) -> None:
        self._method_not_allowed()

    def do_PUT(self) -> None:
        self._method_not_allowed()

    def do_DELETE(self) -> None:
        self._method_not_allowed()

    def do_OPTIONS(self) -> None:
        self._method_not_allowed()

    def do_PATCH(self) -> None:
        self._method_not_allowed()

    def do_CONNECT(self) -> None:
        self._method_not_allowed()

    def do_TRACE(self) -> None:
        self._method_not_allowed()

    def log_message(self, format: str, *args: object) -> None:
        return

    def _forward(self, method: str, body: bytes) -> None:
        target = urlsplit(self.path)
        if target.scheme or target.netloc or target.path != WEBHOOK_PATH:
            self._respond(404, b"Not found\n")
            return
        upstream_target = target.path
        if target.query:
            upstream_target += "?" + target.query

        server = self.server
        assert isinstance(server, WebhookProxyServer)
        connection = HTTPConnection(
            server.upstream_host,
            server.upstream_port,
            timeout=15,
        )
        try:
            connection.putrequest(
                method,
                upstream_target,
                skip_host=True,
                skip_accept_encoding=True,
            )
            connection.putheader(
                "Host", f"{server.upstream_host}:{server.upstream_port}"
            )
            for name, value in self.headers.raw_items():
                lowered = name.casefold()
                if lowered in HOP_BY_HOP_HEADERS or lowered in {
                    "host",
                    "content-length",
                }:
                    continue
                connection.putheader(name, value)
            if method == "POST":
                connection.putheader("Content-Length", str(len(body)))
            connection.endheaders(body if method == "POST" else None)

            response = connection.getresponse()
            response_body = response.read()
            self.send_response_only(response.status, response.reason)
            for name, value in response.getheaders():
                lowered = name.casefold()
                if lowered in HOP_BY_HOP_HEADERS or lowered == "content-length":
                    continue
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response_body)))
            self.end_headers()
            self.wfile.write(response_body)
        except (OSError, HTTPException):
            self._respond(502, b"Webhook upstream is unavailable\n")
        finally:
            connection.close()

    def _method_not_allowed(self) -> None:
        self._respond(405, b"Method not allowed\n", {"Allow": "GET, POST"})

    def _respond(
        self,
        status: int,
        body: bytes,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response_only(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def create_server(
    listen_host: str = LISTEN_HOST,
    listen_port: int = LISTEN_PORT,
    upstream_host: str = UPSTREAM_HOST,
    upstream_port: int = UPSTREAM_PORT,
) -> WebhookProxyServer:
    return WebhookProxyServer(
        (listen_host, listen_port), upstream_host, upstream_port
    )


def main() -> None:
    server = create_server()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
