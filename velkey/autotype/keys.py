"""Turning parsed actions into key events, shared by the typing back-ends."""

import gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk  # noqa: E402


# --------------------------------------------------------------------------
# keystroke compilation (main thread) -> low level events (worker thread)
# --------------------------------------------------------------------------
def _char_keysym(ch):
    return Gdk.unicode_to_keyval(ord(ch))


def _name_keysym(name):
    return Gdk.keyval_from_name(name)


MOD_KEYSYMS = {"shift": "Shift_L", "ctrl": "Control_L", "alt": "Alt_L", "super": "Super_L"}


def flatten(actions, default_delay):
    """Turn parsed actions into [('press', keysym, mods) | ('sleep', s)]"""
    out = []
    delay = default_delay
    for a in actions:
        kind = a[0]
        if kind == "text":
            for ch in a[1]:
                if ch == "\n":
                    out.append(("press", _name_keysym("Return"), frozenset()))
                elif ch == "\r":
                    continue
                elif ch == "\t":
                    out.append(("press", _name_keysym("Tab"), frozenset()))
                else:
                    out.append(("press", _char_keysym(ch), frozenset()))
                out.append(("sleep", delay / 1000.0))
        elif kind == "char":
            ch = a[1]
            mods = a[2]
            ks = _char_keysym(ch.lower() if mods and ch.isalpha() else ch)
            out.append(("press", ks, mods))
            out.append(("sleep", delay / 1000.0))
        elif kind == "key":
            out.append(("press", _name_keysym(a[1]), a[2]))
            out.append(("sleep", delay / 1000.0))
        elif kind == "delay":
            out.append(("sleep", a[1] / 1000.0))
        elif kind == "setdelay":
            delay = a[1]
        elif kind == "pwgate":
            out.append(("pwgate",))
        elif kind == "clearfield":
            out.append(("press", _char_keysym("a"), frozenset(["ctrl"])))
            out.append(("sleep", delay / 1000.0))
            out.append(("press", _name_keysym("BackSpace"), frozenset()))
            out.append(("sleep", delay / 1000.0))
    return out


class TyperError(Exception):
    pass


class PasswordFieldError(Exception):
    """Typing stopped because the focused field is not a password box."""
