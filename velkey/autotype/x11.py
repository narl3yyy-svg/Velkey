"""X11: active window and XTest typing, via ctypes (no python-xlib)."""
import ctypes
import ctypes.util
import os
import time

from .keys import MOD_KEYSYMS, _name_keysym


# --------------------------------------------------------------------------
# X11 via ctypes (no python-xlib needed)
# --------------------------------------------------------------------------
class _X11:
    def __init__(self):
        self.x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        x = self.x
        x.XInitThreads()
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XGetWindowProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long,
                                         ctypes.c_long, ctypes.c_int, ctypes.c_ulong,
                                         ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
                                         ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                                         ctypes.POINTER(ctypes.c_void_p)]
        x.XFree.argtypes = [ctypes.c_void_p]
        x.XKeysymToKeycode.restype = ctypes.c_ubyte
        x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XkbKeycodeToKeysym.restype = ctypes.c_ulong
        x.XkbKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int, ctypes.c_int]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        x.XDisplayKeycodes.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        x.XGetKeyboardMapping.restype = ctypes.POINTER(ctypes.c_ulong)
        x.XGetKeyboardMapping.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        x.XChangeKeyboardMapping.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                             ctypes.POINTER(ctypes.c_ulong), ctypes.c_int]
        x.XGrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong, ctypes.c_int,
                               ctypes.c_int, ctypes.c_int]
        x.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        x.XPending.argtypes = [ctypes.c_void_p]
        x.XConnectionNumber.argtypes = [ctypes.c_void_p]
        x.XSelectInput.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_long]
        x.XSetErrorHandler.restype = ctypes.c_void_p
        self._errh = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda d, e: 0)
        x.XSetErrorHandler(self._errh)
        self.xt = None
        try:
            self.xt = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")
            self.xt.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        except OSError:
            self.xt = None

    def open(self):
        d = self.x.XOpenDisplay(None)
        if not d:
            raise OSError("cannot open X display")
        return d

    def prop(self, dpy, win, name, typ=0):
        atom = self.x.XInternAtom(dpy, name.encode(), 0)
        at, af, ni, ba, data = (ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(),
                                ctypes.c_void_p())
        if self.x.XGetWindowProperty(dpy, win, atom, 0, 65536, 0, typ, ctypes.byref(at), ctypes.byref(af),
                                     ctypes.byref(ni), ctypes.byref(ba), ctypes.byref(data)) != 0:
            return None, 0, 0
        if not data.value:
            return None, 0, 0
        fmt, n = af.value, ni.value
        if fmt == 8:
            val = ctypes.string_at(data.value, n)
        elif fmt == 32:
            val = list((ctypes.c_ulong * n).from_address(data.value))
        else:
            val = None
        self.x.XFree(data)
        return val, fmt, n

    def active_window_title(self):
        dpy = self.open()
        try:
            root = self.x.XDefaultRootWindow(dpy)
            val, fmt, n = self.prop(dpy, root, "_NET_ACTIVE_WINDOW")
            if not val:
                return ""
            win = val[0]
            title, _, _ = self.prop(dpy, win, "_NET_WM_NAME")
            if not title:
                title, _, _ = self.prop(dpy, win, "WM_NAME")
            pid, _, _ = self.prop(dpy, win, "_NET_WM_PID")
            self.last_pid = pid[0] if pid else 0
            return title.decode("utf-8", "replace") if title else ""
        finally:
            self.x.XCloseDisplay(dpy)


_x11 = None


def x11():
    global _x11
    if _x11 is None:
        _x11 = _X11()
    return _x11


class X11Typer:
    name = "X11 XTest"

    def available(self):
        try:
            return x11().xt is not None and bool(os.environ.get("DISPLAY"))
        except OSError:
            return False

    def prepare(self, cb):
        cb(True, None)

    def run(self, events):
        X = x11()
        x, xt = X.x, X.xt
        dpy = X.open()
        try:
            self._wait_modifiers(dpy, X)
            mn, mx = ctypes.c_int(), ctypes.c_int()
            x.XDisplayKeycodes(dpy, ctypes.byref(mn), ctypes.byref(mx))
            scratch = self._find_scratch(dpy, X, mn.value, mx.value)
            modkc = {m: x.XKeysymToKeycode(dpy, _name_keysym(n)) for m, n in MOD_KEYSYMS.items()}
            lvl3 = x.XKeysymToKeycode(dpy, _name_keysym("ISO_Level3_Shift"))
            for ev in events:
                if ev[0] == "sleep":
                    time.sleep(ev[1])
                    continue
                _, ks, mods = ev
                kc = x.XKeysymToKeycode(dpy, ks)
                extra = []
                remapped = False
                if kc:
                    if x.XkbKeycodeToKeysym(dpy, kc, 0, 0) == ks:
                        pass
                    elif x.XkbKeycodeToKeysym(dpy, kc, 0, 1) == ks:
                        extra.append(modkc["shift"])
                    elif lvl3 and x.XkbKeycodeToKeysym(dpy, kc, 0, 2) == ks:
                        extra.append(lvl3)
                    elif lvl3 and x.XkbKeycodeToKeysym(dpy, kc, 0, 3) == ks:
                        extra += [modkc["shift"], lvl3]
                    else:
                        kc = 0
                if not kc and scratch:
                    arr = (ctypes.c_ulong * 2)(ks, ks)
                    x.XChangeKeyboardMapping(dpy, scratch, 2, arr, 1)
                    x.XSync(dpy, 0)
                    time.sleep(0.01)
                    kc = scratch
                    remapped = True
                if not kc:
                    continue
                held = [modkc[m] for m in mods if modkc.get(m)] + extra
                for k in held:
                    xt.XTestFakeKeyEvent(dpy, k, 1, 0)
                xt.XTestFakeKeyEvent(dpy, kc, 1, 0)
                xt.XTestFakeKeyEvent(dpy, kc, 0, 0)
                for k in reversed(held):
                    xt.XTestFakeKeyEvent(dpy, k, 0, 0)
                x.XFlush(dpy)
                if remapped:
                    x.XSync(dpy, 0)
                    time.sleep(0.01)
            if scratch:
                arr = (ctypes.c_ulong * 2)(0, 0)
                x.XChangeKeyboardMapping(dpy, scratch, 2, arr, 1)
            x.XSync(dpy, 0)
        finally:
            x.XCloseDisplay(dpy)

    @staticmethod
    def _find_scratch(dpy, X, mn, mx):
        per = ctypes.c_int()
        m = X.x.XGetKeyboardMapping(dpy, mn, mx - mn + 1, ctypes.byref(per))
        if not m:
            return 0
        try:
            for kc in range(mx, mn - 1, -1):
                base = (kc - mn) * per.value
                if all(m[base + i] == 0 for i in range(per.value)):
                    return kc
        finally:
            X.x.XFree(m)
        return 0

    @staticmethod
    def _wait_modifiers(dpy, X):
        names = ["Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Super_L", "Super_R",
                 "Meta_L", "Meta_R", "ISO_Level3_Shift"]
        codes = [X.x.XKeysymToKeycode(dpy, _name_keysym(n)) for n in names]
        codes = [c for c in codes if c]
        buf = ctypes.create_string_buffer(32)
        end = time.time() + 3
        while time.time() < end:
            X.x.XQueryKeymap(dpy, buf)
            raw = buf.raw
            if not any(raw[c // 8] & (1 << (c % 8)) for c in codes):
                break
            time.sleep(0.02)
        time.sleep(0.05)
