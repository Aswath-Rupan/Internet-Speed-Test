"""Network reachability helpers.

This is deliberately separate from speed_test_logic.py: this module answers
"is there a network at all", while speed_test_logic measures throughput once
we already know we're online.
"""

import socket
from enum import Enum

PROBE_HOSTS = ("8.8.8.8", "1.1.1.1")
PROBE_PORT = 53
PROBE_TIMEOUT_S = 2.5


class NetworkStatus(str, Enum):
    DISCONNECTED = "DISCONNECTED"   # no active network adapter
    NO_INTERNET = "NO_INTERNET"     # adapter is up, but nothing is reachable
    ONLINE = "ONLINE"


def has_network_adapter() -> bool:
    """True if the OS reports a non-loopback local IP (i.e. some adapter is up)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))  # no packet actually sent (UDP)
            ip = sock.getsockname()[0]
            return bool(ip) and not ip.startswith("127.")
    except OSError:
        return False


def check_network_status() -> NetworkStatus:
    if not has_network_adapter():
        return NetworkStatus.DISCONNECTED

    for host in PROBE_HOSTS:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(PROBE_TIMEOUT_S)
                sock.connect((host, PROBE_PORT))
                return NetworkStatus.ONLINE
        except OSError:
            continue
    return NetworkStatus.NO_INTERNET
