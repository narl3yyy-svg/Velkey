"""AutoTyper: picks a typing back-end and runs a sequence on a worker thread."""
import threading
import time

import gi
gi.require_version("Gdk", "3.0")
from gi.repository import GLib  # noqa: E402

from . import env
from .env import session_type
from .keys import PasswordFieldError, TyperError, flatten
from .portal import PortalTyper
from .sequence import parse_sequence
from .tools import ToolTyper
from .x11 import X11Typer


class AutoTyper:
    def __init__(self, config):
        self.config = config
        self._backend = None
        self.busy = False
        self.clipboard = None   # set by the window: clipboard(text or None), main thread only

    def _paste(self, text, timeout=2.0):
        """Worker thread: put `text` on the clipboard (None = blank it) via the
        main thread, and wait until that is done."""
        if self.clipboard is None:
            raise TyperError("cannot type %r: this keyboard layout has no key for it" % (text or ""))
        done = threading.Event()

        def run():
            try:
                self.clipboard(text)
            finally:
                done.set()
            return False
        GLib.idle_add(run)
        done.wait(timeout)

    def backend(self):
        if self._backend is not None:
            return self._backend
        cands = []
        if env.IS_MAC:
            from ..macos import MacTyper
            cands.append(MacTyper())
        elif session_type() == "x11":
            cands.append(X11Typer())
        else:
            cands.append(PortalTyper(self.config))
            cands.append(ToolTyper())
        for c in cands:
            try:
                if c.available():
                    if hasattr(c, "paste_hook") and self.config.get("autotype_paste_unknown", True):
                        c.paste_hook = self._paste
                    self._backend = c
                    return c
            except Exception:
                continue
        return None

    def type_sequence(self, entry, sequence, on_done=None, initial_delay=0.0, wait_before=None,
                      field_check=None):
        """Parse and type `sequence` for `entry` (must be called on main thread).
        `wait_before` is called on the worker thread before typing starts, e.g.
        to wait until the user has let go of the global hot key.
        `field_check(wait)` (worker thread) returns a11y.FieldInfo for the
        focused field of the target; when given, the password is only typed
        into a password box. If the cursor already is in the password box the
        part before {PASSWORD} (user name, Tab) is skipped."""
        if self.busy:
            return
        b = self.backend()
        if b is None:
            if on_done:
                on_done("No keyboard emulation backend available on this system")
            return
        delay = int(self.config.get("autotype_delay", 10))
        actions = parse_sequence(sequence, entry)
        events = flatten(actions, delay)
        self.busy = True

        def ready(ok, err):
            if not ok:
                self.busy = False
                if isinstance(b, PortalTyper):
                    # allow a fresh grant next time
                    self.config.set("portal_restore_token", "")
                if on_done:
                    on_done(err)
                return
            segs = [[]]  # split at each {PASSWORD}
            for ev in events:
                if ev[0] == "pwgate":
                    segs.append([])
                else:
                    segs[-1].append(ev)
            compiled = [b.compile(s) if hasattr(b, "compile") else s for s in segs]

            def work():
                err = None
                try:
                    if wait_before is not None:
                        wait_before()
                    time.sleep(initial_delay)
                    start = 0
                    check = field_check if len(compiled) > 1 else None
                    if check is not None:
                        info = check(False)
                        if not info.known:
                            # the app does not report its fields (e.g. Chrome/Helium by default):
                            # type the whole sequence like KeePass does; the window/URL was checked
                            check = None
                        elif info.password:
                            start = 1  # already in the password box: just the password (and Enter)
                    for i in range(start, len(compiled)):
                        if i > 0 and check is not None and not (i == 1 and start == 1):
                            info = check(True)
                            if not info.password:
                                raise PasswordFieldError(
                                    "The user name was typed, but the password was not: the cursor is not in "
                                    "a password box. Click the password box and use Auto-Type again.")
                        b.run(compiled[i])
                except PasswordFieldError as e:
                    err = str(e)
                except Exception as e:  # noqa
                    err = str(e)
                    if isinstance(b, PortalTyper):
                        b.session = None
                finally:
                    self.busy = False
                if on_done:
                    GLib.idle_add(lambda: (on_done(err), False)[1])
            threading.Thread(target=work, daemon=True).start()
        b.prepare(ready)
