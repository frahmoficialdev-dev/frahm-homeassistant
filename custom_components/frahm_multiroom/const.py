"""Frahm Multiroom: const."""

from datetime import timedelta

DOMAIN = "frahm_multiroom"
MANUFACTURER = "Frahm"

SCAN_INTERVAL = timedelta(seconds=30)
SOCKET_REFRESH_DELAY = 1.0
STREAMING_SCAN_INTERVAL = timedelta(seconds=5)
