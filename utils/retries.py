from __future__ import annotations

import logging
import time
from typing import Callable, TypeVar

T = TypeVar('T')
logger = logging.getLogger(__name__)


def with_retries(
    fn: Callable[[], T],
    max_attempts: int,
    backoff_seconds: float,
    action_name: str,
) -> T:
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:
            attempt += 1
            if attempt >= max_attempts:
                logger.error('%s failed after %s attempts: %s', action_name, attempt, exc)
                raise
            sleep_seconds = backoff_seconds * attempt
            logger.warning(
                '%s failed (attempt %s/%s): %s. Retrying in %.1fs',
                action_name,
                attempt,
                max_attempts,
                exc,
                sleep_seconds,
            )
            time.sleep(sleep_seconds)
