"""Owns the session's readings: in-memory history, running CSV log, and export.

Kept free of any tkinter dependency so it can be unit-tested (or reused by a
CLI / headless mode) without a display.
"""

import csv
import datetime
import os
from typing import List, Optional

from models import CSV_FIELDNAMES, Reading

MAX_READINGS_IN_MEMORY = 1000


class SessionLogger:
    def __init__(self, log_file: str = "speed_log.csv"):
        self.log_file = log_file
        self.readings: List[Reading] = []

    def add(self, reading: Reading) -> None:
        self.readings.append(reading)
        if len(self.readings) > MAX_READINGS_IN_MEMORY:
            self.readings.pop(0)
        self._append_to_log(reading)

    def averages(self, limit: Optional[int] = None) -> Optional[dict]:
        successful = [r for r in self.readings if r.status == "OK"]
        if not successful:
            return None
        
        if limit is not None:
            targets = successful[-limit:]
        else:
            targets = successful
            
        n = len(targets)
        return {
            "count": n,
            "download": sum(r.download for r in targets) / n,
            "upload": sum(r.upload for r in targets) / n,
            "ping": sum(r.ping for r in targets) / n,
        }

    def _append_to_log(self, reading: Reading) -> None:
        file_exists = os.path.isfile(self.log_file)
        try:
            with open(self.log_file, mode="a", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
                if not file_exists or os.path.getsize(self.log_file) == 0:
                    writer.writeheader()
                writer.writerow(reading.as_dict())
        except OSError:
            pass  # Auto-logging is best-effort; a write failure shouldn't crash the UI.

    def export_csv(self) -> str:
        """Writes all in-memory readings to a fresh timestamped CSV and returns its path.

        Raises ValueError if there is nothing to export yet.
        """
        if not self.readings:
            raise ValueError("No readings to export yet.")
        filename = f"speed_readings_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        with open(filename, mode="w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
            writer.writeheader()
            writer.writerows(r.as_dict() for r in self.readings)
        return filename
