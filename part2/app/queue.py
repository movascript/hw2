"""Queue stored as one name per line.

The HTTP server must call these functions. Tests call them directly,
with a temporary directory, and do not start Docker.
"""

from __future__ import annotations

import fcntl
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def _queue_lock(queue_path: Path) -> Iterator[None]:
    """Acquire an exclusive lock on a fixed sibling lock file."""
    lock_path = queue_path.parent / "queue.lock"
    with open(lock_path, "a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _atomic_write(queue_path: Path, content: str) -> None:
    """Write content to a unique temp file in the same directory and replace atomically."""
    fd, tmp_name = tempfile.mkstemp(dir=queue_path.parent, prefix=".queue-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            tmp_file.write(content)
            tmp_file.flush()
        os.replace(tmp_name, queue_path)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number."""
    if not isinstance(name, str) or "\n" in name or "\r" in name:
        raise ValueError("invalid name")
    cleaned = name.strip()
    if not cleaned or len(cleaned) > 40:
        raise ValueError("invalid name")

    queue_path = Path(path)
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with _queue_lock(queue_path):
        lines = (
            queue_path.read_text(encoding="utf-8").splitlines()
            if queue_path.exists()
            else []
        )
        lines.append(cleaned)
        _atomic_write(queue_path, "\n".join(lines) + "\n")
        return len(lines)


def take(path: str | Path) -> str:
    """Remove and return the first name."""
    queue_path = Path(path)
    if not queue_path.parent.exists():
        raise LookupError("queue is empty")
    with _queue_lock(queue_path):
        if not queue_path.exists():
            raise LookupError("queue is empty")
        lines = queue_path.read_text(encoding="utf-8").splitlines()
        if not lines:
            raise LookupError("queue is empty")
        first = lines.pop(0)
        remaining = ("\n".join(lines) + "\n") if lines else ""
        _atomic_write(queue_path, remaining)
        return first