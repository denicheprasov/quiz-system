import threading
import time
from typing import Dict, Tuple

MAX_FAILED_ATTEMPTS = 5
WINDOW_SECONDS = 300
LOCKOUT_SECONDS = 300

_failures: Dict[str, Tuple[int, float]] = {}
_lock = threading.Lock()


def _key(username: str) -> str:
    return (username or "").strip().lower()


def _prune(now: float) -> None:
    expired = [k for k, (_, last_ts) in _failures.items() if now - last_ts > WINDOW_SECONDS]
    for k in expired:
        _failures.pop(k, None)


def is_login_locked(username: str) -> bool:
    key = _key(username)
    if not key:
        return False
    now = time.monotonic()
    with _lock:
        _prune(now)
        count, last_ts = _failures.get(key, (0, now))
        if count >= MAX_FAILED_ATTEMPTS and now - last_ts <= LOCKOUT_SECONDS:
            return True
        if count >= MAX_FAILED_ATTEMPTS:
            _failures.pop(key, None)
    return False


def register_login_failure(username: str) -> None:
    key = _key(username)
    if not key:
        return
    now = time.monotonic()
    with _lock:
        count, last_ts = _failures.get(key, (0, now))
        if now - last_ts > WINDOW_SECONDS:
            count = 0
        _failures[key] = (count + 1, now)


def reset_login_failures(username: str) -> None:
    key = _key(username)
    with _lock:
        _failures.pop(key, None)
