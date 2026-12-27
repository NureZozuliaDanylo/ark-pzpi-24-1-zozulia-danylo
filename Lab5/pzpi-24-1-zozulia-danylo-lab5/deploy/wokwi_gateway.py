"""Gateway between the device simulated in Wokwi and the deployed server.

The simulated ESP32 computes elliptic curve operations dozens of times slower than the real chip,
so its TLS handshake does not end before the server drops the connection. The simulated device
therefore sends the requests of its API over HTTP to this computer (host.wokwi.internal), and the
gateway passes them to the server over HTTPS. A real board connects to the server directly.

Usage:  python deploy/wokwi_gateway.py [--server https://bedwise-bzvj.onrender.com] [--port 8090]
"""

import argparse
import contextlib
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_SERVER = "https://bedwise-bzvj.onrender.com"
DEFAULT_PORT = 8090
# Only the device API is passed on: the gateway must not become an open proxy to the server.
ALLOWED_PREFIX = "/api/v1/iot/"
FORWARDED_HEADERS = ("X-Device-Key", "Content-Type")
TIMEOUT_S = 60  # a sleeping service of the free plan starts in up to a minute


class GatewayHandler(BaseHTTPRequestHandler):
    server_url = DEFAULT_SERVER
    protocol_version = "HTTP/1.1"  # the device keeps one connection for the whole exchange

    def do_GET(self) -> None:
        self.forward()

    def do_POST(self) -> None:
        self.forward()

    def forward(self) -> None:
        if not self.path.startswith(ALLOWED_PREFIX):
            self.answer(404, b'{"detail":"not a device request"}', "application/json")
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        headers = {name: self.headers[name] for name in FORWARDED_HEADERS if self.headers.get(name)}
        request = urllib.request.Request(self.server_url + self.path, body, headers, method=self.command)
        started = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                code, content, kind = response.status, response.read(), response.headers.get("Content-Type")
        except urllib.error.HTTPError as error:
            code, content, kind = error.code, error.read(), error.headers.get("Content-Type")
        except (urllib.error.URLError, TimeoutError) as error:
            code, content, kind = 502, f'{{"detail":"{type(error).__name__}"}}'.encode(), "application/json"
        print(f"{self.command} {self.path} -> {code} in {time.monotonic() - started:.1f} s", flush=True)
        self.answer(code, content, kind or "application/json")

    def answer(self, code: int, content: bytes, kind: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        """The standard log line is replaced by the shorter one in forward()."""


def main() -> None:
    parser = argparse.ArgumentParser(description="HTTP to HTTPS gateway for the device in Wokwi.")
    parser.add_argument("--server", default=DEFAULT_SERVER)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    arguments = parser.parse_args()
    GatewayHandler.server_url = arguments.server.rstrip("/")
    # Only programs of this computer (the Wokwi gateway among them) may connect.
    gateway = ThreadingHTTPServer(("127.0.0.1", arguments.port), GatewayHandler)
    print(f"http://127.0.0.1:{arguments.port}{ALLOWED_PREFIX} -> {GatewayHandler.server_url}", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        gateway.serve_forever()


if __name__ == "__main__":
    main()
