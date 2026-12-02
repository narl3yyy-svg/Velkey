"""Auto-Type from the main window and the global hot key."""

from gi.repository import GLib

from .. import autotype, browser, dialogs
from .common import APP_NAME


class AutoTypeMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ========================================================== auto-type
    def autotype_selected(self):
        """Toolbar / Ctrl+V: type the selected entry into the window behind Velkey,
        but only if that window belongs to the entry (title, URL / domain or a
        window association), so a password is never typed into the wrong site."""
        e = self.selected_entry()
        if not e or self.app.typer.busy:
            return
        self.iconify()  # hand focus back to the window the user came from
        GLib.timeout_add(600, lambda: (self.app.probe.get_active(
            lambda title, cls="": self._autotype_selected_into(e, title, cls)), False)[1])

    def _autotype_selected_into(self, e, title, cls):
        require = self.config.get("autotype_require_match")
        if (cls and "velkey" in cls.lower()) or (title and title.endswith("— " + APP_NAME)):
            self._autotype_refused("Click into the login form of the site first, then use Auto-Type.")
            return
        seq = autotype.match_sequence(e, title, True, self._page_url(title, cls),
                                       self.config.get("autotype_strict_host"))
        if seq is None and require:
            if not title:
                why = "Velkey could not detect the active window, so it cannot check that it belongs to “%s”." % e.title
            else:
                why = "The active window “%s” does not match “%s” (title, URL or window association)." % (title, e.title)
            self._autotype_refused(why + " Nothing was typed.")
            return
        def done(err):
            self._autotype_done(err)
            if not self.config.get("autotype_minimize_after"):
                self.deiconify()
        self.app.typer.type_sequence(e, seq or e.effective_sequence(), done, initial_delay=0.1,
                                     field_check=self._field_check(self.app.probe.last_pid))
        e.touch(modify=False)

    @staticmethod
    def _page_url(title, app=""):
        """URL of the page in the browser window, or ''. Browser session files
        first; on macOS, Safari's URL comes from AppleScript."""
        url = browser.url_for_window(title)
        if not url and autotype.IS_MAC:
            from .. import macos
            url = macos.browser_url(app)
        return url

    def _autotype_refused(self, why):
        self.deiconify()
        self.present()
        self.set_status("Auto-Type cancelled: " + why, 10)
        self.app.notify("Auto-Type cancelled", why)

    def _field_check(self, pid):
        """Checker for 'only type the password into a password box', or None."""
        if not self.config.get("autotype_password_field_only"):
            return None
        tr = self.app.focus
        return lambda wait: tr.wait_for_password_field(pid) if wait else tr.field_from_thread(pid)

    def _autotype_done(self, err):
        if err:
            self.set_status("Auto-Type: %s" % err, 10)
            self.app.notify("Auto-Type", err)

    def global_autotype(self):
        if self.app.typer.busy:
            return
        if getattr(self, "_picker", None) is not None:
            # a picker is already open: bring it back instead of opening another
            self._picker.present()
            self.app.probe.activate(None, self._picker.get_title())
            return
        self.app.probe.get_active(self._global_autotype_with)

    def _global_autotype_with(self, title, cls="", _tries=0):
        if (cls and "velkey" in cls.lower()) or (title and title.endswith("— " + APP_NAME)):
            # Velkey itself is focused: behave like KeePass and ignore
            return
        if not self._any_unlocked():
            if not self.db_path:
                self.present()
                return
            self._pending_autotype = title
            self.show()
            self.deiconify()
            self.present()
            self.set_status("Unlock the database to continue Auto-Type", 6)
            self.unlock_pw.grab_focus()
            return
        target = self.app.probe.last_id
        check = self._field_check(self.app.probe.last_pid)
        hk = self.app.hotkey
        wait = hk.wait_released if hk is not None else None
        url = self._page_url(title, cls)
        open_dbs = [d.db for d in self.docs() if d.db is not None]  # every unlocked tab
        matches = []
        for db in open_dbs:
            matches += autotype.find_matches(db, title, self.config.get("autotype_match_url"), url,
                                             self.config.get("autotype_strict_host"))
        require = self.config.get("autotype_require_match")
        if not matches and not url and title and _tries < 2:
            # browsers save the tab list ~2.5 s after a page loads: look again shortly
            GLib.timeout_add(1300, lambda: (self._global_autotype_with(title, cls, _tries + 1), False)[1])
            return
        if not matches and (title or require):
            # never type a password into a window that does not belong to it
            where = " (%s)" % url.split("://", 1)[-1].split("/", 1)[0] if url else ""
            msg = ("No entry matches the window “%s”%s. Nothing was typed." % (title, where)) if title else \
                  "The active window could not be detected. Nothing was typed."
            self.app.notify("Auto-Type", msg)
            self.set_status(msg, 8)
            return
        if len(matches) == 1 and not self.config.get("autotype_always_show_dialog"):
            e, seq = matches[0]
            self.app.typer.type_sequence(e, seq, self._autotype_done, initial_delay=0.05, wait_before=wait,
                                         field_check=check)
            e.touch(modify=False)
            return

        def pick(e, seq):
            e.touch(modify=False)
            # the picker had focus: give it back to the target window before typing
            self.app.probe.activate(target, title)
            GLib.timeout_add(300, lambda: (self.app.typer.type_sequence(e, seq, self._autotype_done,
                                                                        initial_delay=0.15,
                                                                        field_check=check), False)[1])
        picker = dialogs.AutoTypePicker(self.db or open_dbs[0], matches or None, title, pick)
        self._picker = picker
        picker.connect("destroy", lambda *_: setattr(self, "_picker", None))
        # Wayland: a window from a background app does not get focus on its own
        GLib.timeout_add(150, lambda: (self.app.probe.activate(None, picker.get_title()), False)[1])
