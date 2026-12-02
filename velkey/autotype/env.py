"""Which platform / desktop Velkey runs on. Pure, no GTK."""
import os
import sys


IS_MAC = sys.platform == "darwin"


def session_type():
    if IS_MAC:
        return "macos"
    if os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":
        return "wayland"
    return "x11"


def is_kde():
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def is_gnome():
    return "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
