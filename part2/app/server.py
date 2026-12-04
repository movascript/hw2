"""HTTP API for the lab queue."""

from __future__ import annotations

from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path

from app.queue import join as file_join, take as file_take


class QueueHTTPServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        join_fn: Callable[[str], int],
        take_fn: Callable[[], str],
    ) -> None:
        self.join_fn = join_fn
        self.take_fn = take_fn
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
                ticket = self.server.join_fn(payload["name"])
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                self._send_text(400, "invalid request")
                return
            except Exception:
                self._send_text(503, "backend unavailable")
                return
            self._send_text(200, str(ticket))
        elif self.path == "/next":
            try:
                name = self.server.take_fn()
            except LookupError:
                self._send_text(404, "empty")
                return
            except Exception:
                self._send_text(503, "backend unavailable")
                return
            self._send_text(200, name)
        else:
            self._send_text(404, "not found")


def serve(
    host: str,
    port: int,
    data_dir: str,
    join_fn: Callable[[str], int] | None = None,
    take_fn: Callable[[], str] | None = None,
) -> None:
    """Listen until the process is stopped."""
    queue_path = Path(data_dir) / "queue.txt"
    resolved_join = join_fn or (lambda name: file_join(queue_path, name))
    resolved_take = take_fn or (lambda: file_take(queue_path))
    server = QueueHTTPServer((host, port), resolved_join, resolved_take)
    try:
        server.serve_forever()
    finally:
        server.server_close()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    backend = os.environ.get("QUEUE_BACKEND", "file").lower()

    if backend == "redis":
        from app.redis_queue import RedisQueue

        rq = RedisQueue(
            host=os.environ.get("REDIS_HOST", "db"),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            password=os.environ.get("REDIS_PASSWORD"),
        )
        serve("0.0.0.0", port, data_dir, join_fn=rq.join, take_fn=rq.take)
    else:
        serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()