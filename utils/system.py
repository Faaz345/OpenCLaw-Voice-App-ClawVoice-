from __future__ import annotations

import getpass
import hashlib
import socket
import uuid
from datetime import datetime, timezone


def get_username() -> str:
    return getpass.getuser()


def get_utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_device_id() -> str:
    hostname = socket.gethostname()
    mac = uuid.getnode()
    raw = f'{hostname}:{mac}'
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:24]
