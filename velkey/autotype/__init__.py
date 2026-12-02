"""Auto-Type: KeePass-compatible keystroke sequences, matching entries to the
active window, keyboard emulation and the global hot key.

Modules:
  * matching : which entry belongs to the active window / page (security-critical,
               pure: imports without GTK)
  * sequence : {PLACEHOLDER} sequences and field references (pure)
  * env      : platform / desktop detection (pure)
  * keys, x11, portal, tools, typer : turning sequences into key presses
               X11 XTest (ctypes) | Wayland: xdg-desktop-portal RemoteDesktop
               (KDE, GNOME), falling back to `wtype` / `ydotool`; macOS: macos.py
  * probe    : active window: KWin scripting (KDE X11 + Wayland) | X11 _NET_ACTIVE_WINDOW
  * hotkey   : KDE kglobalaccel (X11 + Wayland) | X11 XGrabKey | macOS;
               anything else: bind `velkey --auto-type` (install.sh does GNOME)

Everything stays reachable as `autotype.<name>`. The GTK-dependent parts load
on first use, so `velkey.autotype.matching` works without a display. The
platform flag lives in `env` (patch `autotype.env.IS_MAC`, not `autotype.IS_MAC`).
"""
import importlib

from . import env, matching, sequence  # noqa: F401  (pure modules)
from .env import (  # noqa: F401
    is_gnome,
    is_kde,
    session_type,
)
from .sequence import (  # noqa: F401
    DEFAULT_SEQUENCE,
    LITERALS,
    MOD_CHARS,
    SPECIAL_KEYS,
    _FIELD_CODES,
    _REF_RE,
    _token,
    field_value,
    parse_sequence,
    resolve_refs,
)
from .matching import (  # noqa: F401
    _assoc_hit,
    _domain_hit,
    _wild,
    find_matches,
    match_sequence,
)

_LAZY = {
    # keys
    "MOD_KEYSYMS": "keys",
    "PasswordFieldError": "keys",
    "TyperError": "keys",
    "_char_keysym": "keys",
    "_name_keysym": "keys",
    "flatten": "keys",
    # x11
    "X11Typer": "x11",
    "_X11": "x11",
    "_x11": "x11",
    "x11": "x11",
    # portal
    "PortalTyper": "portal",
    # tools
    "ToolTyper": "tools",
    # typer
    "AutoTyper": "typer",
    # probe
    "KWIN_IFACE_XML": "probe",
    "MINIMIZE_WATCH_JS": "probe",
    "MINIMIZE_WATCH_PLUGIN": "probe",
    "WindowProbe": "probe",
    "_unlink": "probe",
    # hotkey
    "GNOME_PATH": "hotkey",
    "GNOME_SCHEMA": "hotkey",
    "GlobalHotkey": "hotkey",
    "KDE_ACTION": "hotkey",
    "MOD_ORDER": "hotkey",
    "NAMED_KEYS": "hotkey",
    "QT_ALT": "hotkey",
    "QT_CTRL": "hotkey",
    "QT_META": "hotkey",
    "QT_MODS": "hotkey",
    "QT_SHIFT": "hotkey",
    "format_hotkey": "hotkey",
    "hotkey_from_event": "hotkey",
    "hotkey_valid": "hotkey",
    "parse_hotkey": "hotkey",
    "qt_to_spec": "hotkey",
    "spec_to_gdk_name": "hotkey",
    "spec_to_gnome": "hotkey",
    "spec_to_qt": "hotkey",
}


def __getattr__(name):
    if name == "IS_MAC":
        return env.IS_MAC
    mod = _LAZY.get(name)
    if mod is None:
        raise AttributeError("module %r has no attribute %r" % (__name__, name))
    value = getattr(importlib.import_module("." + mod, __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(_LAZY) | {"IS_MAC"})
