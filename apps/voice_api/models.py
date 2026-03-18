from __future__ import annotations

from dataclasses import dataclass


@dataclass
class EventMessage:
    kind: str
    payload: dict
