"""Wayland typing through the xdg-desktop-portal RemoteDesktop interface
(KDE, GNOME)."""
import random
import time

import gi
gi.require_version("Gdk", "3.0")
from gi.repository import GLib, Gdk, Gio  # noqa: E402

from .keys import MOD_KEYSYMS, _char_keysym, _name_keysym


class PortalTyper:
    """Keyboard emulation through org.freedesktop.portal.RemoteDesktop.
    The compositor asks the user once to allow remote input; Velkey asks the
    portal to remember the grant (restore token) where supported."""
    name = "RemoteDesktop portal"
    DEST = "org.freedesktop.portal.Desktop"
    PATH = "/org/freedesktop/portal/desktop"
    IFACE = "org.freedesktop.portal.RemoteDesktop"

    def __init__(self, config):
        self.paste_hook = None  # set by AutoTyper: puts text on the clipboard (main thread)
        self.config = config
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        except GLib.Error:
            self.bus = None  # no session bus (e.g. no desktop session): not available
        self.session = None
        self._closed_sub = None

    def available(self):
        if self.bus is None:
            return False
        try:
            r = self.bus.call_sync(self.DEST, self.PATH, "org.freedesktop.DBus.Properties", "Get",
                                   GLib.Variant("(ss)", (self.IFACE, "AvailableDeviceTypes")),
                                   None, Gio.DBusCallFlags.NONE, 2000, None)
            return bool(r.unpack()[0] & 1)
        except GLib.Error:
            return False

    def _request(self, method, params_fn, cb):
        token = "velkey%d" % random.randint(1, 1 << 30)
        sender = self.bus.get_unique_name()[1:].replace(".", "_")
        path = "/org/freedesktop/portal/desktop/request/%s/%s" % (sender, token)
        holder = {}

        def on_response(conn, snd, p, iface, sig, params):
            self.bus.signal_unsubscribe(holder["sub"])
            code, results = params.unpack()
            cb(code, results)
        holder["sub"] = self.bus.signal_subscribe(self.DEST, "org.freedesktop.portal.Request", "Response",
                                                  path, None, Gio.DBusSignalFlags.NO_MATCH_RULE, on_response)

        def done(bus, res):
            try:
                bus.call_finish(res)
            except GLib.Error as e:
                self.bus.signal_unsubscribe(holder["sub"])
                cb(2, {"error": e.message})
        self.bus.call(self.DEST, self.PATH, self.IFACE, method, params_fn(token), None,
                      Gio.DBusCallFlags.NONE, -1, None, done)

    def prepare(self, cb):
        if self.session:
            cb(True, None)
            return

        def created(code, res):
            if code != 0 or "session_handle" not in res:
                cb(False, "The remote input portal refused to create a session")
                return
            session = res["session_handle"]

            def selected(code, res):
                if code != 0:
                    cb(False, "Keyboard access was not granted")
                    return

                def started(code, res):
                    if code != 0:
                        cb(False, "Keyboard access was denied")
                        return
                    tok = res.get("restore_token")
                    if tok:
                        self.config.set("portal_restore_token", tok)
                    self.session = session
                    self._closed_sub = self.bus.signal_subscribe(
                        self.DEST, "org.freedesktop.portal.Session", "Closed", session, None,
                        Gio.DBusSignalFlags.NONE, lambda *a: self._on_closed())
                    cb(True, None)
                self._request("Start", lambda t: GLib.Variant("(osa{sv})", (session, "", {
                    "handle_token": GLib.Variant("s", t)})), started)

            def sel_params(t):
                opts = {"handle_token": GLib.Variant("s", t), "types": GLib.Variant("u", 1),
                        "persist_mode": GLib.Variant("u", 2)}
                tok = self.config.get("portal_restore_token")
                if tok:
                    opts["restore_token"] = GLib.Variant("s", tok)
                return GLib.Variant("(oa{sv})", (session, opts))
            self._request("SelectDevices", sel_params, selected)

        self._request("CreateSession", lambda t: GLib.Variant("(a{sv})", ({
            "handle_token": GLib.Variant("s", t),
            "session_handle_token": GLib.Variant("s", "velkeys%d" % random.randint(1, 1 << 30))},)),
            created)

    def _on_closed(self):
        self.session = None
        if self._closed_sub:
            self.bus.signal_unsubscribe(self._closed_sub)
            self._closed_sub = None

    def compile(self, events):
        """Map keysyms to evdev keycodes using the compositor's keymap (main thread)."""
        km = Gdk.Keymap.get_for_display(Gdk.Display.get_default())

        def lookup(ks):
            ok, keys = km.get_entries_for_keyval(ks)
            if not ok or not keys:
                return None
            # Prefer the main keyboard block (evdev 1-83: letters, digits, punctuation,
            # the number pad) over extra keys some layouts also map, e.g. '$' on
            # KEY_DOLLAR (434), '(' on KEY_KPLEFTPAREN (179) or '<' on the ISO key (86):
            # many apps (browsers, XWayland) ignore those, so the character went missing.
            keys = sorted(keys, key=lambda k: (k.group != 0, not 1 <= k.keycode - 8 <= 83, k.level))
            return keys[0]

        def code_of(name):
            k = lookup(_name_keysym(name))
            return k.keycode - 8 if k else None
        modcodes = {m: code_of(n) for m, n in MOD_KEYSYMS.items()}
        lvl3 = code_of("ISO_Level3_Shift")
        v_key = lookup(_char_keysym("v"))
        can_paste = self.paste_hook is not None and modcodes["ctrl"] is not None and v_key is not None
        out = []
        for ev in events:
            if ev[0] == "sleep":
                if not (out and out[-1][0] == "paste"):  # keep a run of pasted characters together
                    out.append(ev)
                continue
            _, ks, mods = ev
            k = lookup(ks)
            held = [("code", modcodes[m]) for m in mods if modcodes.get(m) is not None]
            uni = Gdk.keyval_to_unicode(ks)
            if can_paste and not mods and uni and (k is None or k.group != 0 or k.level > 3):
                # no key for it in this layout (é, ß, ¼ on a US keyboard): the compositor
                # would drop it, so it is pasted instead
                if out and out[-1][0] == "paste":
                    out[-1] = ("paste", out[-1][1] + chr(uni), out[-1][2], out[-1][3])
                else:
                    out.append(("paste", chr(uni), ("code", modcodes["ctrl"]), ("code", v_key.keycode - 8)))
                continue
            if k is not None and k.group == 0 and k.level <= 3:
                if k.level in (1, 3) and modcodes["shift"] is not None:
                    held.append(("code", modcodes["shift"]))
                if k.level in (2, 3) and lvl3 is not None:
                    held.append(("code", lvl3))
                main = ("code", k.keycode - 8)
            else:
                main = ("sym", ks)
            out.append(("press", main, held))
        return out

    def run(self, compiled):
        time.sleep(0.15)
        s = self.session

        def send(item, down):
            kind, val = item
            if kind == "code":
                self.bus.call_sync(self.DEST, self.PATH, self.IFACE, "NotifyKeyboardKeycode",
                                   GLib.Variant("(oa{sv}iu)", (s, {}, val, 1 if down else 0)),
                                   None, Gio.DBusCallFlags.NONE, 2000, None)
            else:
                self.bus.call_sync(self.DEST, self.PATH, self.IFACE, "NotifyKeyboardKeysym",
                                   GLib.Variant("(oa{sv}iu)", (s, {}, val, 1 if down else 0)),
                                   None, Gio.DBusCallFlags.NONE, 2000, None)
        for ev in compiled:
            if ev[0] == "sleep":
                time.sleep(ev[1])
                continue
            if ev[0] == "paste":
                _, text, ctrl, v = ev
                self.paste_hook(text)          # on the clipboard, marked secret
                try:
                    time.sleep(0.05)
                    send(ctrl, True)
                    send(v, True)
                    send(v, False)
                    send(ctrl, False)
                    time.sleep(0.3)            # the app fetches the text now
                finally:
                    self.paste_hook(None)      # blank the clipboard again
                continue
            _, main, held = ev
            for h in held:
                send(h, True)
            send(main, True)
            send(main, False)
            for h in reversed(held):
                send(h, False)
