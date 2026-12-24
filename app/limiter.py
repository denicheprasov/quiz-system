import os

from slowapi import Limiter
from slowapi.util import get_remote_address

RATE_LIMIT_ENABLED = os.environ.get("RATE_LIMIT_ENABLED", "1") == "1"

limiter = Limiter(key_func=get_remote_address)


def rate_limit(rule: str):
    """Лимит запросов по IP. Если RATE_LIMIT_ENABLED=0 — декоратор ничего не делает.

    Endpoint, к которому применяется декоратор, обязан принимать `request: Request`.
    """
    if RATE_LIMIT_ENABLED:
        return limiter.limit(rule)

    def _noop(func):
        return func

    return _noop
