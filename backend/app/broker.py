"""Log streaming broker for the residual WebSocket.

Default implementation is an in-process, thread-safe buffer that an async
consumer polls — robust across the worker-thread / event-loop boundary without
extra infrastructure. A Redis pub/sub implementation can be swapped in when
REDIS_URL is configured (multi-process deployments).
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator
from dataclasses import dataclass, field


@dataclass
class _Channel:
    messages: list[str] = field(default_factory=list)
    done: bool = False


class InMemoryBroker:
    def __init__(self) -> None:
        self._channels: dict[str, _Channel] = {}
        self._lock = threading.Lock()

    def _channel(self, run_id: str) -> _Channel:
        with self._lock:
            return self._channels.setdefault(run_id, _Channel())

    def publish(self, run_id: str, message: str) -> None:
        chan = self._channel(run_id)
        with self._lock:
            chan.messages.append(message)

    def close(self, run_id: str) -> None:
        chan = self._channel(run_id)
        with self._lock:
            chan.done = True

    def reset(self, run_id: str) -> None:
        with self._lock:
            self._channels.pop(run_id, None)

    def history(self, run_id: str) -> list[str]:
        chan = self._channel(run_id)
        with self._lock:
            return list(chan.messages)

    def is_done(self, run_id: str) -> bool:
        chan = self._channel(run_id)
        with self._lock:
            return chan.done

    async def subscribe(self, run_id: str, poll_interval: float = 0.05,
                        timeout: float = 600.0) -> AsyncIterator[str]:
        """Yield messages for a run as they arrive, then stop when closed."""
        chan = self._channel(run_id)
        index = 0
        waited = 0.0
        while True:
            with self._lock:
                pending = chan.messages[index:]
                index = len(chan.messages)
                done = chan.done
            for msg in pending:
                yield msg
            if done and not pending:
                return
            if not pending:
                waited += poll_interval
                if waited >= timeout:
                    return
            else:
                waited = 0.0
            await asyncio.sleep(poll_interval)


# Module-level singleton broker (per process).
broker = InMemoryBroker()
