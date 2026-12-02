"""The global Auto-Type hot key: parsing / formatting key specs and
registering them (KDE kglobalaccel, X11, GNOME, macOS)."""
import ctypes
import subprocess
import threading
import time

import gi
gi.require_version("Gdk", "3.0")
from gi.repository import GLib, Gdk, Gio  # noqa: E402

from . import env
from .env import is_gnome, is_kde, session_type
from .keys import _name_keysym
from .x11 import x11


# --------------------------------------------------------------------------
# global hot key
# --------------------------------------------------------------------------
QT_SHIFT, QT_CTRL, QT_ALT, QT_META = 0x02000000, 0x04000000, 0x08000000, 0x10000000


MOD_ORDER = ("Ctrl", "Alt", "Shift", "Meta")
QT_MODS = {"Ctrl": QT_CTRL, "Alt": QT_ALT, "Shift": QT_SHIFT, "Meta": QT_META}
# display name -> (Qt key code, Gdk key name)
NAMED_KEYS = {
    "Space": (0x20, "space"), "Tab": (0x01000001, "Tab"), "Return": (0x01000004, "Return"),
    "Insert": (0x01000006, "Insert"), "Delete": (0x01000007, "Delete"), "Pause": (0x01000008, "Pause"),
    "Print": (0x01000009, "Print"), "Home": (0x01000010, "Home"), "End": (0x01000011, "End"),
    "Left": (0x01000012, "Left"), "Up": (0x01000013, "Up"), "Right": (0x01000014, "Right"),
    "Down": (0x01000015, "Down"), "PgUp": (0x01000016, "Page_Up"), "PgDown": (0x01000017, "Page_Down"),
    "Backspace": (0x01000003, "BackSpace"),
}
for _i in range(1, 36):
    NAMED_KEYS["F%d" % _i] = (0x01000030 + _i - 1, "F%d" % _i)


def parse_hotkey(spec):
    """'Ctrl+Alt+Shift+Z' -> (set of canonical modifiers, key name)"""
    parts = [p.strip() for p in (spec or "").replace(" ", "").split("+")]
    if spec and spec.rstrip().endswith("++"):
        parts = parts[:-2] + ["+"]
    parts = [p for p in parts if p]
    alias = {"ctrl": "Ctrl", "control": "Ctrl", "primary": "Ctrl", "alt": "Alt", "shift": "Shift",
             "meta": "Meta", "super": "Meta", "win": "Meta"}
    mods = {alias[p.lower()] for p in parts[:-1] if p.lower() in alias}
    key = parts[-1] if parts else "Z"
    if len(key) == 1:
        key = key.upper()
    else:
        for name in NAMED_KEYS:
            if name.lower() == key.lower():
                key = name
    return mods, key


def format_hotkey(mods, key):
    return "+".join([m for m in MOD_ORDER if m in mods] + [key])


def hotkey_valid(spec):
    mods, key = parse_hotkey(spec)
    return bool(mods) and (len(key) == 1 and ord(key) < 127 or key in NAMED_KEYS)


def spec_to_qt(spec):
    mods, key = parse_hotkey(spec)
    q = 0
    for m in mods:
        q |= QT_MODS[m]
    if key in NAMED_KEYS:
        q |= NAMED_KEYS[key][0]
    elif len(key) == 1:
        q |= ord(key.upper())
    return q


def qt_to_spec(q):
    mods = {m for m, bit in QT_MODS.items() if q & bit}
    code = q & 0x01FFFFFF
    key = None
    for name, (qc, _g) in NAMED_KEYS.items():
        if qc == code:
            key = name
    if key is None and 0x20 < code < 0x7F:
        key = chr(code).upper()
    return format_hotkey(mods, key) if key else None


def spec_to_gdk_name(key):
    if key in NAMED_KEYS:
        return NAMED_KEYS[key][1]
    return key.lower()


def spec_to_gnome(spec):
    mods, key = parse_hotkey(spec)
    pre = {"Ctrl": "<Primary>", "Alt": "<Alt>", "Shift": "<Shift>", "Meta": "<Super>"}
    return "".join(pre[m] for m in MOD_ORDER if m in mods) + spec_to_gdk_name(key)


def hotkey_from_event(ev):
    """Build a spec from a Gdk key event, or None if only modifiers are held."""
    kv = ev.keyval
    if kv in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R, Gdk.KEY_Control_L, Gdk.KEY_Control_R, Gdk.KEY_Alt_L,
              Gdk.KEY_Alt_R, Gdk.KEY_Super_L, Gdk.KEY_Super_R, Gdk.KEY_Meta_L, Gdk.KEY_Meta_R,
              Gdk.KEY_ISO_Level3_Shift, Gdk.KEY_Caps_Lock, Gdk.KEY_Num_Lock):
        return None
    st = ev.state
    mods = set()
    if st & Gdk.ModifierType.CONTROL_MASK:
        mods.add("Ctrl")
    if st & Gdk.ModifierType.MOD1_MASK:
        mods.add("Alt")
    if st & Gdk.ModifierType.SHIFT_MASK:
        mods.add("Shift")
    if st & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK | Gdk.ModifierType.MOD4_MASK):
        mods.add("Meta")
    # the unshifted key on that physical key (Shift+1 -> "1", not "!")
    try:
        km = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
        ok, _keys, vals = km.get_entries_for_keycode(ev.hardware_keycode)
        if ok and vals:
            kv = vals[0]
    except Exception:
        pass
    name = Gdk.keyval_name(kv) or ""
    for disp, (_q, gname) in NAMED_KEYS.items():
        if gname == name:
            return format_hotkey(mods, disp)
    uni = Gdk.keyval_to_unicode(kv)
    if uni and 0x20 < uni < 0x7F:
        return format_hotkey(mods, chr(uni).upper())
    return None


KDE_ACTION = ["velkey", "auto-type", "Velkey", "Global Auto-Type"]
GNOME_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/velkey/"
GNOME_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"


class GlobalHotkey:
    def __init__(self, conn, spec, callback):
        self.conn = conn
        self.spec = spec
        self.callback = callback
        self.backend = "none"
        self.error = None
        self._sub = None
        self._last = 0
        self._x11 = None
        self._stopped = False
        self._sub_rel = None
        self._released = threading.Event()
        self._released.set()
        self._mac = None

    def wait_released(self, timeout=2.0):
        """Block (worker thread) until the hot key and its modifiers are let go.
        Typing while Ctrl+Alt+Shift are still held would turn every typed
        character into a shortcut instead of text."""
        if self.backend == "macOS":
            self._released.wait(timeout)  # typing also waits until the modifier keys are up
        elif self.backend.startswith("KDE") and self._sub_rel is not None:
            self._released.wait(timeout)
            time.sleep(0.25)  # the modifiers usually come up just after the key
        elif self.backend != "X11":  # X11 typing checks the real key state itself
            time.sleep(0.7)

    def _fire(self):
        if self._stopped:
            return
        now = time.time()
        if now - self._last < 0.4:
            return
        self._last = now
        self._released.clear()
        GLib.timeout_add(3000, lambda: (self._released.set(), False)[1])  # never wait forever
        GLib.idle_add(lambda: (self.callback(), False)[1])

    def start(self, force=False):
        """force=True: the user picked a new key in Velkey, override what the
        desktop remembers; otherwise keep a key the user set in KDE settings."""
        self.error = None
        if env.IS_MAC:
            self._start_mac()
            return
        if not hotkey_valid(self.spec):
            self.error = "invalid hot key %s" % self.spec
        if is_kde() and self.conn is not None:
            try:
                self._kde(force)
                self.backend = "KDE global shortcuts"
                return
            except Exception as e:
                self.error = str(e)
        if is_gnome():
            self.backend = "GNOME keyboard shortcut"
            if force:
                self._gnome()
            return
        if session_type() == "x11":
            try:
                self._start_x11()
                self.backend = "X11"
                return
            except Exception as e:
                self.error = str(e)
        self.backend = "external"

    def _start_mac(self):
        from .. import macos
        self.backend = "none"
        mods, key = parse_hotkey(self.spec)
        code = macos.hotkey_code(mods, key, NAMED_KEYS) if hotkey_valid(self.spec) else None
        if code is None:
            self.error = "invalid hot key %s" % self.spec
            return
        if self._mac is None:
            self._mac = macos.HotKey(self._fire, self._released.set)
        try:
            err = self._mac.register(*code)
        except Exception as e:
            err = "could not register the hot key (%s)" % e
        if err:
            self.error = err
        else:
            self.backend = "macOS"

    def stop(self):
        self._stopped = True
        if self._mac is not None:
            self._mac.unregister()
        if self._sub is not None and self.conn is not None:
            self.conn.signal_unsubscribe(self._sub)
            self._sub = None
        if self._sub_rel is not None and self.conn is not None:
            self.conn.signal_unsubscribe(self._sub_rel)
            self._sub_rel = None
        if self._x11 is not None:
            X, dpy, kc, mask = self._x11
            try:
                root = X.x.XDefaultRootWindow(dpy)
                X.x.XUngrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong]
                for extra in (0, 2, 16, 18):
                    X.x.XUngrabKey(dpy, kc, mask | extra, root)
                X.x.XFlush(dpy)
            except Exception:
                pass
            self._x11 = None

    def block(self, blocked):
        """Temporarily disable all desktop global shortcuts (KDE) while recording."""
        if self.backend.startswith("KDE") and self.conn is not None:
            try:
                self.conn.call_sync("org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel",
                                    "blockGlobalShortcuts", GLib.Variant("(b)", (blocked,)), None,
                                    Gio.DBusCallFlags.NONE, 2000, None)
            except Exception:
                pass

    # ---- KDE
    def _kde(self, force):
        c = self.conn
        call = lambda m, v: c.call_sync("org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel",
                                        m, v, None, Gio.DBusCallFlags.NONE, 3000, None)
        call("doRegister", GLib.Variant("(as)", (KDE_ACTION,)))
        keys = [([spec_to_qt(self.spec), 0, 0, 0],)]
        call("setShortcutKeys", GLib.Variant("(asa(ai)u)", (KDE_ACTION, keys, 1)))  # IsDefault
        flags = 2 | (4 if force else 0)                                            # SetPresent [| NoAutoloading]
        active = call("setShortcutKeys", GLib.Variant("(asa(ai)u)", (KDE_ACTION, keys, flags))).unpack()[0]
        q = active[0][0][0] if active and active[0][0] else 0
        if not q:
            self.error = "%s is already used by another application" % self.spec
        else:
            actual = qt_to_spec(q)
            if actual and actual != self.spec:
                self.spec = actual  # user changed it in KDE System Settings
        if self._sub is None:
            self._sub = c.signal_subscribe("org.kde.kglobalaccel", "org.kde.kglobalaccel.Component",
                                           "globalShortcutPressed", "/component/velkey", None,
                                           Gio.DBusSignalFlags.NONE, self._on_kde)
        if self._sub_rel is None:
            self._sub_rel = c.signal_subscribe("org.kde.kglobalaccel", "org.kde.kglobalaccel.Component",
                                               "globalShortcutReleased", "/component/velkey", None,
                                               Gio.DBusSignalFlags.NONE, self._on_kde_released)

    def _on_kde(self, conn, sender, path, iface, sig, params):
        comp, shortcut, _ts = params.unpack()
        if shortcut == "auto-type":
            self._fire()

    def _on_kde_released(self, conn, sender, path, iface, sig, params):
        if params.unpack()[1] == "auto-type":
            self._released.set()

    # ---- GNOME (binding created by install.sh)
    def _gnome(self):
        try:
            out = subprocess.run(["gsettings", "get", "org.gnome.settings-daemon.plugins.media-keys",
                                  "custom-keybindings"], capture_output=True, text=True).stdout
            if GNOME_PATH not in out:
                self.error = "run install.sh to create the GNOME shortcut"
                return
            subprocess.run(["gsettings", "set", "%s:%s" % (GNOME_SCHEMA, GNOME_PATH), "binding",
                            spec_to_gnome(self.spec)], check=True)
        except Exception as e:
            self.error = str(e)

    # ---- X11
    def _start_x11(self):
        X = x11()
        mods, key = parse_hotkey(self.spec)
        mask = 0
        if "Shift" in mods:
            mask |= 1
        if "Ctrl" in mods:
            mask |= 4
        if "Alt" in mods:
            mask |= 8
        if "Meta" in mods:
            mask |= 64
        dpy = X.open()
        root = X.x.XDefaultRootWindow(dpy)
        kc = X.x.XKeysymToKeycode(dpy, _name_keysym(spec_to_gdk_name(key)))
        if not kc:
            raise RuntimeError("unknown hot key")
        for extra in (0, 2, 16, 18):  # CapsLock / NumLock variants
            X.x.XGrabKey(dpy, kc, mask | extra, root, 0, 1, 1)
        X.x.XSync(dpy, 0)
        self._x11 = (X, dpy, kc, mask)
        ev = ctypes.create_string_buffer(256)

        def loop():
            while not self._stopped:
                X.x.XNextEvent(dpy, ev)
                if ctypes.c_int.from_buffer(ev).value == 2:  # KeyPress
                    self._fire()
        threading.Thread(target=loop, daemon=True).start()
