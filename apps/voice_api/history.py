from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_chat_history(path: Path, limit: int = 200) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    lines = path.read_text(encoding='utf-8').splitlines()
    result: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        try:
            result.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return result
