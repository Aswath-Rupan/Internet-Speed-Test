"""Shared data types used across the speed widget modules."""

from dataclasses import asdict, dataclass
from enum import Enum


class Phase(str, Enum):
    """Mirrors the phase strings emitted by speed_test_logic.run_speed_test."""
    IDLE = "IDLE"
    PING = "PING"
    DOWNLOAD = "DOWNLOAD"
    UPLOAD = "UPLOAD"
    COMPLETE = "COMPLETE"


CSV_FIELDNAMES = ["timestamp", "download", "upload", "ping", "status"]


@dataclass
class Reading:
    timestamp: str
    download: float
    upload: float
    ping: float
    status: str = "OK"

    def as_dict(self) -> dict:
        return asdict(self)
