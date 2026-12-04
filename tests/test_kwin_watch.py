"""KDE Wayland: the minimize watcher must really start, even when a KWin script
of the same name is left over from a Velkey that did not shut down cleanly, and
when KWin gives it the number of a script that is still running."""
import unittest
from unittest import mock

from tests.helpers import HAVE_GI, needs_gi

if HAVE_GI:
    from gi.repository import GLib
    from velkey.autotype import probe as P


class FakeKWin:
    """KWin's /Scripting as observed on Plasma 6: an unloaded script lingers for
    a few calls; loadScript of a name that is still loaded hands back the old
    script; a new script is numbered by how many are loaded, and if that
    number's D-Bus path is taken, "run" on it reaches the other script."""
    def __init__(self, leftover=False, others=()):
        self.scripts = []  # [name, id, running, file]
        self.dying = {}
        self.ran = []  # files that were run
        if leftover:
            self._add(P.MINIMIZE_WATCH_PLUGIN, "old.js", running=True)
        for name in others:
            self._add(name, name + ".js", running=True)

    def _add(self, name, path, running=False):
        sid = len(self.scripts)
        self.scripts.append([name, sid, running, path])
        if running:
            self.ran.append(path)
        return sid

    def _find(self, name):
        return next((s for s in self.scripts if s[0] == name), None)

    def _run(self, s):
        if not s[2]:
            s[2] = True
            self.ran.append(s[3])

    def get_unique_name(self):
        return ":1.42"

    def _tick(self):
        for name in list(self.dying):
            self.dying[name] -= 1
            if self.dying[name] <= 0:
                del self.dying[name]
                self.scripts.remove(self._find(name))

    def call_sync(self, dest, path, iface, method, params, *a):
        self._tick()
        if method == "isScriptLoaded":
            return GLib.Variant("(b)", (self._find(params.unpack()[0]) is not None,))
        if method == "unloadScript":
            name = params.unpack()[0]
            if self._find(name) is not None:
                self.dying[name] = 3
            return GLib.Variant("(b)", (True,))
        if method == "loadScript":
            file, name = params.unpack()
            old = self._find(name)
            if old is not None:
                return GLib.Variant("(i)", (old[1],))
            return GLib.Variant("(i)", (self._add(name, file),))
        if method == "run":  # the first script registered at that path
            sid = int(path.rsplit("Script", 1)[1])
            self._run(next(s for s in self.scripts if s[1] == sid))
            return None
        if method == "start":
            for s in self.scripts:
                self._run(s)
            return None
        raise AssertionError(method)

    def call(self, dest, path, iface, method, params, *a):
        self.call_sync(dest, path, iface, method, params)


@needs_gi
class TestMinimizeWatch(unittest.TestCase):
    def start(self, leftover=False, others=()):
        kwin = FakeKWin(leftover, others)
        p = P.WindowProbe(None)
        p.conn, p._reg = kwin, 1
        files = []
        real_run = p._run_kwin

        def run_kwin(js, plugin=None):  # remember which file is ours
            real_mkstemp = P.tempfile.mkstemp

            def mkstemp(**kw):
                fd, path = real_mkstemp(**kw)
                files.append(path)
                return fd, path
            with mock.patch.object(P.tempfile, "mkstemp", mkstemp):
                return real_run(js, plugin)
        p._run_kwin = run_kwin
        # remove the script file right away instead of after 10 s
        with mock.patch.object(P.GLib, "timeout_add_seconds", lambda s, f: f()):
            ok = p.watch_minimize(lambda caption: None)
        return ok, kwin, files[0]

    def test_starts_without_leftover(self):
        ok, kwin, ours = self.start()
        self.assertTrue(ok)
        self.assertIn(ours, kwin.ran)

    def test_replaces_leftover_script(self):
        ok, kwin, ours = self.start(leftover=True)
        self.assertTrue(ok)
        self.assertEqual(kwin.ran, ["old.js", ours])

    def test_runs_when_number_is_taken(self):
        # leftover is #0, another app's script #1; once the leftover is gone
        # ours is numbered 1 too, and "run" on Script1 reaches the other one
        ok, kwin, ours = self.start(leftover=True, others=["other-app"])
        self.assertTrue(ok)
        self.assertIn(ours, kwin.ran)


if __name__ == "__main__":
    unittest.main()
