"""Redis-backed queue implementation for Bonus Part 1."""

from __future__ import annotations

import redis


def _validate_name(name: str) -> str:
    if not isinstance(name, str) or "\n" in name or "\r" in name:
        raise ValueError("invalid name")
    cleaned = name.strip()
    if not cleaned or len(cleaned) > 40:
        raise ValueError("invalid name")
    return cleaned


class RedisQueue:
    def __init__(
        self,
        host: str = "db",
        port: int = 6379,
        password: str | None = None,
        key: str = "lab:queue",
    ) -> None:
        self.key = key
        self.client = redis.Redis(
            host=host,
            port=port,
            password=password or None,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )

    def join(self, name: str) -> int:
        cleaned = _validate_name(name)
        try:
            # RPUSH atomically appends and returns the new length (ticket number).
            return int(self.client.rpush(self.key, cleaned))
        except redis.RedisError as exc:
            raise OSError("redis unavailable") from exc

    def take(self) -> str:
        try:
            # LPOP atomically removes and returns the first element, or None if empty.
            item = self.client.lpop(self.key)
        except redis.RedisError as exc:
            raise OSError("redis unavailable") from exc
        if item is None:
            raise LookupError("queue is empty")
        return str(item)

    def length(self) -> int:
        try:
            return int(self.client.llen(self.key))
        except redis.RedisError as exc:
            raise OSError("redis unavailable") from exc