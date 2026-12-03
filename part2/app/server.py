# test comment

"""HTTP API for the lab queue."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.queue import join, take


class QueueHTTPServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], queue_path: Path) -> None:
        self.queue_path = queue_path
        super().__init__(server_address, QueueHandler)


class QueueHandler(BaseHTTPRequestHandler):
    server: QueueHTTPServer

    def _send_text(self, status: int, body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_text(200, "ok")
        else:
            self._send_text(404, "not found")

    def do_POST(self) -> None:
        if self.path == "/join":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
                if not isinstance(payload, dict) or "name" not in payload:
                    raise ValueError("missing name")
                ticket = join(self.server.queue_path, payload["name"])
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                self._send_text(400, "invalid request")
                return
            self._send_text(200, str(ticket))
        elif self.path == "/next":
            try:
                name = take(self.server.queue_path)
            except LookupError:
                self._send_text(404, "empty")
                return
            self._send_text(200, name)
        else:
            self._send_text(404, "not found")


def serve(host: str, port: int, data_dir: str) -> None:
    """Listen until the process is stopped. Use join and take from app.queue."""
    queue_path = Path(data_dir) / "queue.txt"
    server = QueueHTTPServer((host, port), queue_path)
    try:
        server.serve_forever()
    finally:
        server.server_close()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()