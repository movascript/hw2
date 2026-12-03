"""Queue stored as one name per line.

The HTTP server must call these functions. Tests call them directly,
with a temporary directory, and do not start Docker.
"""

from __future__ import annotations

from pathlib import Path


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number."""
    if not isinstance(name, str) or "\n" in name or "\r" in name:
        raise ValueError("invalid name")
    cleaned = name.strip()
    if not cleaned or len(cleaned) > 40:
        raise ValueError("invalid name")

    queue_path = Path(path)
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    lines = (
        queue_path.read_text(encoding="utf-8").splitlines()
        if queue_path.exists()
        else []
    )
    lines.append(cleaned)
    queue_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def take(path: str | Path) -> str:
    """Remove and return the first name."""
    queue_path = Path(path)
    if not queue_path.exists():
        raise LookupError("queue is empty")
    lines = queue_path.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise LookupError("queue is empty")
    first = lines.pop(0)
    remaining = ("\n".join(lines) + "\n") if lines else ""
    queue_path.write_text(remaining, encoding="utf-8")
    return first