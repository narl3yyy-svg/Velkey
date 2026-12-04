"""Active window detection (KWin scripting, X11, macOS)."""
import os
import random
import tempfile

import gi
gi.require_version("Gdk", "3.0")
from gi.repository import GLib, Gio  # noqa: E402

from . import env
from .env import is_kde, session_type
from .x11 import x11


# --------------------------------------------------------------------------
# active window detection
# --------------------------------------------------------------------------
KWIN_IFACE_XML = """<node><interface name="io.github.velkey.KWin">
<method name="Window"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
<method name="Minimized"><arg type="s" direction="in"/></method>
</interface></node>"""

# Stays loaded while Velkey runs: reports when one of Velkey's windows is
# minimized. On Wayland GTK 3 is never told, so "minimize to tray" and "lock
# on minimize" would otherwise not work.
MINIMIZE_WATCH_JS = """
var pid = %d, seen = {};
function report(w) {
  if (w.minimized) callDBus(%s, "/io/github/velkey/KWin", "io.github.velkey.KWin", "Minimized", String(w.caption));
}
function hook(w) {
  if (!w || w.pid != pid || seen[w.internalId]) return;
  seen[w.internalId] = true;
  if (w.minimizedChanged) w.minimizedChanged.connect(function () { report(w); });
}
var ws = workspace.windowList ? workspace.windowList() : workspace.clientList();
for (var i = 0; i < ws.length; i++) hook(ws[i]);
if (workspace.windowAdded) workspace.windowAdded.connect(hook);
else if (workspace.clientAdded) workspace.clientAdded.connect(hook);
if (workspace.clientMinimized) workspace.clientMinimized.connect(function (w) { if (w.pid == pid) report(w); });
"""
MINIMIZE_WATCH_PLUGIN = "velkey-minimize-watch"


def _unlink(path):
    try:
        os.unlink(path)
    except OSError:
        pass


class WindowProbe:
    def __init__(self, conn):
        self.conn = conn
        self._pending = []
        self._reg = None
        self.last_id = ""
        self.last_pid = 0
        self._on_minimized = None
        self._watching = False
        if is_kde() and conn is not None:
            try:
                info = Gio.DBusNodeInfo.new_for_xml(KWIN_IFACE_XML)
                self._reg = conn.register_object("/io/github/velkey/KWin", info.interfaces[0],
                                                 self._on_call, None, None)
            except Exception:
                self._reg = None

    def _on_call(self, conn, sender, path, iface, method, params, inv):
        if method == "Minimized":
            inv.return_value(None)
            if self._on_minimized is not None:
                self._on_minimized(params.unpack()[0])
            return
        caption, cls, wid, pid = params.unpack()
        self.last_id = wid
        try:
            self.last_pid = int(pid)
        except ValueError:
            self.last_pid = 0
        inv.return_value(None)
        pend, self._pending = self._pending, []
        for cb in pend:
            cb(caption, cls)

    def get_active(self, cb):
        """Calls cb(title, wm_class) asynchronously; title '' if unknown.
        On KDE, `self.last_id` is the KWin id of that window afterwards."""
        self.last_id = ""
        self.last_pid = 0
        if env.IS_MAC:
            from .. import macos
            title, app, pid = macos.frontmost()
            self.last_pid, self.last_id = pid, str(pid or "")
            cb(title, "velkey" if pid == os.getpid() else app)
            return
        if self._reg is not None:
            try:
                self._kwin(cb)
                return
            except Exception:
                pass
        if session_type() == "x11":
            try:
                X = x11()
                title = X.active_window_title()
                self.last_pid = getattr(X, "last_pid", 0)
                cb(title, "")
                return
            except Exception:
                pass
        cb("", "")

    def _kwin(self, cb):
        name = self.conn.get_unique_name()
        js = ('var w = workspace.activeWindow || workspace.activeClient;'
              'callDBus("%s", "/io/github/velkey/KWin", "io.github.velkey.KWin", "Window",'
              ' w ? String(w.caption) : "", w ? String(w.resourceClass) : "",'
              ' w ? String(w.internalId) : "", w ? String(w.pid) : "0");' % name)
        done = {"v": False}
        cleanup = self._run_kwin(js)

        def finish(title, cls):
            if done["v"]:
                return
            done["v"] = True
            cleanup()
            cb(title, cls)
        self._pending.append(finish)
        GLib.timeout_add(800, lambda: (finish("", ""), False)[1])

    def activate(self, window_id=None, caption=None):
        """Bring a window to the front and give it keyboard focus (KDE only).
        Wayland does not let an app focus windows itself, KWin can."""
        if env.IS_MAC:  # macOS: window_id is the app's pid; a caption means one of Velkey's own windows
            from .. import macos
            return macos.activate(int(window_id) if window_id else os.getpid())
        if self._reg is None or not (window_id or caption):
            return False
        import json
        js = ('var ws = workspace.windowList ? workspace.windowList() : workspace.clientList();'
              'var id = %s, cap = %s;'
              'for (var i = 0; i < ws.length; i++) {'
              '  var w = ws[i];'
              '  if ((id && String(w.internalId) == id) || (!id && String(w.caption) == cap)) {'
              '    if (w.minimized) w.minimized = false;'
              '    if (workspace.windowList) workspace.activeWindow = w; else workspace.activeClient = w;'
              '    break;'
              '  }'
              '}' % (json.dumps(window_id or ""), json.dumps(caption or "")))
        try:
            cleanup = self._run_kwin(js)
        except Exception:
            return False
        GLib.timeout_add(1500, lambda: (cleanup(), False)[1])
        return True

    def focus_previous(self, pid):
        """Bring the window used before Velkey to the front (KDE only), so
        Velkey ends up behind it: the topmost normal window that is not
        Velkey, preferring one on the same monitor. Returns True if tried."""
        if env.IS_MAC:  # hide Velkey (like ⌘H): the app used before comes forward
            from .. import macos
            return macos.hide_self()
        if self._reg is None:
            return False
        js = ('var ws = workspace.stackingOrder, me = workspace.activeWindow, pick = null;'
              'function ok(w) {'
              '  return w && w.pid != %d && w.normalWindow && !w.minimized && !w.skipTaskbar &&'
              '    (w.onAllDesktops || !w.desktops || w.desktops.indexOf(workspace.currentDesktop) >= 0);'
              '}'
              'for (var i = ws.length - 1; i >= 0 && !pick; i--)'
              '  if (ok(ws[i]) && (!me || ws[i].output == me.output)) pick = ws[i];'
              'for (var j = ws.length - 1; j >= 0 && !pick; j--) if (ok(ws[j])) pick = ws[j];'
              'if (pick) workspace.activeWindow = pick;' % int(pid))
        try:
            cleanup = self._run_kwin(js)
        except Exception:
            return False
        GLib.timeout_add(1500, lambda: (cleanup(), False)[1])
        return True

    def watch_minimize(self, cb):
        """KDE Wayland: call cb(window_title) when one of Velkey's windows is
        minimized. Returns True if the watch is running."""
        if self._reg is None or self._watching:
            return self._watching
        import json
        # A script of that name left over from a Velkey that did not shut down
        # cleanly (crash, killed, session ended) would keep KWin from loading
        # ours, and minimizing would never be reported: remove it first and
        # wait until KWin has really dropped it.
        self._unload(MINIMIZE_WATCH_PLUGIN, wait=True)
        self._wait_unloaded(MINIMIZE_WATCH_PLUGIN)
        js = MINIMIZE_WATCH_JS % (os.getpid(), json.dumps(self.conn.get_unique_name()))
        try:
            self._watch_cleanup = self._run_kwin(js, MINIMIZE_WATCH_PLUGIN)
        except Exception:
            return False
        self._on_minimized = cb
        self._watching = True
        return True

    def stop_watching(self):
        if self._watching:
            self._watching = False
            self._on_minimized = None
            self._unload(MINIMIZE_WATCH_PLUGIN, wait=True)
            self._watch_cleanup()  # removes the script file

    def _is_loaded(self, plugin):
        try:
            r = self.conn.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded",
                                    GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE, 1000, None)
            return bool(r.unpack()[0])
        except Exception:
            return False

    def _wait_unloaded(self, plugin, timeout=1.0):
        """KWin removes an unloaded script a moment later; until then it refuses
        to load another script of the same name."""
        import time
        end = time.monotonic() + timeout
        while self._is_loaded(plugin) and time.monotonic() < end:
            time.sleep(0.02)

    def _unload(self, plugin, wait=False):
        try:
            args = ("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                    GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE)
            if wait:
                self.conn.call_sync(*args, 1000, None)
            else:
                self.conn.call(*args, -1, None, None, None)
        except Exception:
            pass

    def _run_kwin(self, js, plugin=None):
        """Load and run a KWin script; returns a function that unloads it.
        With a plugin name the script stays loaded until unloaded."""
        keep = plugin is not None
        fd, path = tempfile.mkstemp(suffix=".js", prefix="velkey-")
        with os.fdopen(fd, "w") as f:
            f.write(js)
        plugin = plugin or "velkey-%d" % random.randint(1, 1 << 30)

        def cleanup():
            try:
                os.unlink(path)
            except OSError:
                pass
            try:
                self.conn.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
                               GLib.Variant("(s)", (plugin,)), None, Gio.DBusCallFlags.NONE, -1, None, None)
            except Exception:
                pass
        try:
            r = self.conn.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript",
                                    GLib.Variant("(ss)", (path, plugin)), None, Gio.DBusCallFlags.NONE,
                                    2000, None)
            sid = r.unpack()[0]
            if sid < 0:  # KWin refused, e.g. a script of that name is still loaded
                raise RuntimeError("KWin did not load the script")
            # KWin numbers scripts by how many are loaded, so after another
            # script was unloaded ours can get the number (and D-Bus path) of
            # one that is still running; "run" on that path then does nothing.
            # Scripting.start runs every loaded script that is not running yet.
            try:
                self.conn.call_sync("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "start", None, None,
                                    Gio.DBusCallFlags.NONE, 2000, None)
                if keep:
                    GLib.timeout_add_seconds(10, lambda: (_unlink(path), False)[1])
                return cleanup
            except GLib.Error:
                pass  # older KWin: run it by its path
            for p in ("/Scripting/Script%d" % sid, "/%d" % sid):
                try:
                    self.conn.call_sync("org.kde.KWin", p, "org.kde.kwin.Script", "run", None, None,
                                        Gio.DBusCallFlags.NONE, 2000, None)
                    if keep:  # stays loaded; KWin has read the file by then
                        GLib.timeout_add_seconds(10, lambda: (_unlink(path), False)[1])
                    return cleanup
                except GLib.Error:
                    continue
        except Exception:
            cleanup()
            raise
        cleanup()
        raise RuntimeError("could not run KWin script")
