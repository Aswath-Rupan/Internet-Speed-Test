"""
Network speed test wrapper around the `speedtest` library.

Adds:
- A TCP-connect ping fallback when the library's ICMP-based ping is
  missing or clearly wrong (e.g. > PING_SANITY_THRESHOLD_MS).
- Progress/phase callbacks for UI integration.
- Defensive error handling so a single failed step doesn't silently
  re-run (and double-count bandwidth) or crash with an opaque traceback.

Typical usage:

    result = run_speed_test(
        on_phase=lambda phase: print(f"-> {phase}"),
        on_progress=lambda phase, mbps: print(f"{phase}: {mbps} Mbps"),
    )
    print(result)
"""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass
from typing import Callable, Optional

import speedtest

# --- Tunable constants -------------------------------------------------

PING_SANITY_THRESHOLD_MS = 1000.0     # above this, the reported ping is suspect
SOCKET_PING_TIMEOUT_S = 2.0
SOCKET_PING_PORT = 53                  # DNS port, open on public resolvers
SOCKET_PING_HOSTS = ("8.8.8.8", "1.1.1.1")
PROGRESS_MIN_INTERVAL_S = 0.05         # avoid firing progress callbacks too often

PhaseCallback = Optional[Callable[[str], None]]
ProgressCallback = Optional[Callable[[str, float], None]]


@dataclass
class SpeedTestResult:
    download_mbps: float
    upload_mbps: float
    ping_ms: float

    def __iter__(self):
        # Preserves the old tuple-unpacking call signature:
        # download, upload, ping = run_speed_test()
        return iter((self.download_mbps, self.upload_mbps, self.ping_ms))


class SpeedTestError(RuntimeError):
    """Raised when the speed test cannot be completed at all."""


def _measure_ping_via_sockets(hosts=SOCKET_PING_HOSTS,
                               port: int = SOCKET_PING_PORT,
                               timeout: float = SOCKET_PING_TIMEOUT_S) -> Optional[float]:
    """Fallback ping using a raw TCP connect handshake, averaged over `hosts`."""
    samples = []
    for host in hosts:
        try:
            start = time.time()
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(timeout)
                sock.connect((host, port))
            samples.append((time.time() - start) * 1000.0)
        except OSError:
            continue  # try the next host
    if not samples:
        return None
    return sum(samples) / len(samples)


def _make_throughput_callback(phase: str, on_progress: ProgressCallback):
    """
    Builds a speedtest-compatible callback that reports cumulative-average
    throughput for `phase` at most once every PROGRESS_MIN_INTERVAL_S.
    """
    state = {"bytes": 0, "start": time.time()}

    def _callback(i, total, **kwargs):
        # Newer speedtest-cli versions call back with start=/end= markers
        # around the actual data chunks; ignore those, only count data.
        if "start" in kwargs or "end" in kwargs:
            return
        state["bytes"] += i
        elapsed = time.time() - state["start"]
        if elapsed > PROGRESS_MIN_INTERVAL_S and on_progress:
            mbps = (state["bytes"] * 8) / (elapsed * 1_000_000)
            on_progress(phase, round(mbps, 2))

    return _callback


def _get_ping(st: "speedtest.Speedtest") -> float:
    raw_ping = st.results.ping
    if raw_ping is None or raw_ping <= 0 or raw_ping > PING_SANITY_THRESHOLD_MS:
        fallback = _measure_ping_via_sockets()
        if fallback is not None:
            raw_ping = fallback
        # If the fallback also fails, keep whatever `speedtest` reported
        # (even if suspicious) rather than pretending we have no data.
    return round(raw_ping, 2)


def run_speed_test(
    on_progress: ProgressCallback = None,
    on_phase: PhaseCallback = None,
) -> SpeedTestResult:
    """
    Run a full download/upload/ping speed test.

    Args:
        on_progress: called as on_progress(phase, mbps) during DOWNLOAD/UPLOAD.
        on_phase: called as on_phase(phase) when entering PING, DOWNLOAD,
            UPLOAD, or COMPLETE.

    Raises:
        SpeedTestError: if the test infrastructure (client init or server
            selection) fails. Download/upload failures are NOT silently
            retried without callbacks -- they raise so the caller knows
            the measurement is incomplete.
    """
    try:
        st = speedtest.Speedtest()
    except Exception as exc:
        raise SpeedTestError(f"Could not initialize speedtest client: {exc}") from exc

    if on_phase:
        on_phase("PING")
    try:
        st.get_best_server()
    except Exception as exc:
        raise SpeedTestError(f"Could not find a speedtest server: {exc}") from exc

    ping_ms = _get_ping(st)

    if on_phase:
        on_phase("DOWNLOAD")
    try:
        download_mbps = st.download(callback=_make_throughput_callback("DOWNLOAD", on_progress))
        download_mbps /= 1_000_000
    except Exception as exc:
        raise SpeedTestError(f"Download test failed: {exc}") from exc

    if on_phase:
        on_phase("UPLOAD")
    try:
        upload_mbps = st.upload(callback=_make_throughput_callback("UPLOAD", on_progress))
        upload_mbps /= 1_000_000
    except Exception as exc:
        raise SpeedTestError(f"Upload test failed: {exc}") from exc

    if on_phase:
        on_phase("COMPLETE")

    return SpeedTestResult(
        download_mbps=round(download_mbps, 2),
        upload_mbps=round(upload_mbps, 2),
        ping_ms=ping_ms,
    )


if __name__ == "__main__":
    result = run_speed_test(
        on_phase=lambda phase: print(f"[phase] {phase}"),
        on_progress=lambda phase, mbps: print(f"[{phase}] {mbps} Mbps"),
    )
    print(result)
