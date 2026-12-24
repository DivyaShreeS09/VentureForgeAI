"""Analysis events."""

from __future__ import annotations

import queue
import threading

_lock = threading.Lock()
_subscribers: dict[str, list[queue.Queue]] = {}


def subscribe(analysis_id: str) -> queue.Queue:
    q: queue.Queue = queue.Queue()
    with _lock:
        _subscribers.setdefault(analysis_id, []).append(q)
    return q


def unsubscribe(analysis_id: str, q: queue.Queue) -> None:
    with _lock:
        subscribers = _subscribers.get(analysis_id)
        if not subscribers:
            return
        if q in subscribers:
            subscribers.remove(q)
        if not subscribers:
            _subscribers.pop(analysis_id, None)


def publish(analysis_id: str, event: dict) -> None:
    with _lock:
        subscribers = list(_subscribers.get(analysis_id, []))
    for q in subscribers:
        q.put(event)
