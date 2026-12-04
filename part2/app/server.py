"""HTTP API for the lab queue."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.metrics import (
    normalize_route,
    record_db_op,
    record_error,
    record_request,
    render_metrics,
)
from app.queue import join as file_join
from app.queue import take as file_take


class QueueHTTPServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        join_fn: Callable[[str], int],
        take_fn: Callable[[], str],
        length_fn: Callable[[], int] | None = None,
    ) -> None:
        self.join_fn = join_fn
        self.take_fn = take_fn
        self.length_fn = length_fn
        super().__init__(server_address, QueueHandler)


class QueueHandler(BaseHTTPRequestHandler):
    server: QueueHTTPServer

    def _send_text(
        self,
        status: int,
        body: str | bytes,
        content_type: str = "text/plain; charset=utf-8",
    ) -> None:
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _finish(self, method: str, route: str, status: int, start: float) -> None:
        record_request(method, route, status, time.perf_counter() - start)

    def do_GET(self) -> None:
        start = time.perf_counter()
        route = normalize_route(self.path)
        if route == "/health":
            self._send_text(200, "ok")
            self._finish("GET", route, 200, start)
        elif route == "/metrics":
            payload, ctype = render_metrics(self.server.length_fn)
            self._send_text(200, payload, content_type=ctype)
            self._finish("GET", route, 200, start)
        else:
            self._send_text(404, "not found")
            record_error(route, 404, "not_found")
            self._finish("GET", route, 404, start)

    def do_POST(self) -> None:
        start = time.perf_counter()
        route = normalize_route(self.path)
        if route == "/join":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
                if not isinstance(payload, dict) or "name" not in payload:
                    raise ValueError("missing name")
                db_start = time.perf_counter()
                try:
                    ticket = self.server.join_fn(payload["name"])
                finally:
                    record_db_op("join", time.perf_counter() - db_start)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
                self._send_text(400, "invalid request")
                record_error(route, 400, "validation")
                self._finish("POST", route, 400, start)
                return
            except OSError:
                self._send_text(503, "backend unavailable")
                record_error(route, 503, "db_unavailable")
                self._finish("POST", route, 503, start)
                return
            self._send_text(200, str(ticket))
            self._finish("POST", route, 200, start)
        elif route == "/next":
            db_start = time.perf_counter()
            try:
                name = self.server.take_fn()
            except LookupError:
                record_db_op("take", time.perf_counter() - db_start)
                self._send_text(404, "empty")
                record_error(route, 404, "empty_queue")
                self._finish("POST", route, 404, start)
                return
            except OSError:
                record_db_op("take", time.perf_counter() - db_start)
                self._send_text(503, "backend unavailable")
                record_error(route, 503, "db_unavailable")
                self._finish("POST", route, 503, start)
                return
            record_db_op("take", time.perf_counter() - db_start)
            self._send_text(200, name)
            self._finish("POST", route, 200, start)
        else:
            self._send_text(404, "not found")
            record_error(route, 404, "not_found")
            self._finish("POST", route, 404, start)


def serve(
    host: str,
    port: int,
    data_dir: str,
    join_fn: Callable[[str], int] | None = None,
    take_fn: Callable[[], str] | None = None,
    length_fn: Callable[[], int] | None = None,
) -> None:
    """Listen until the process is stopped."""
    queue_path = Path(data_dir) / "queue.txt"
    resolved_join = join_fn or (lambda name: file_join(queue_path, name))
    resolved_take = take_fn or (lambda: file_take(queue_path))
    server = QueueHTTPServer((host, port), resolved_join, resolved_take, length_fn)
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
        serve(
            "0.0.0.0",
            port,
            data_dir,
            join_fn=rq.join,
            take_fn=rq.take,
            length_fn=rq.length,
        )
    else:
        serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()