"""Locking, idle / screensaver / minimize handling and quitting."""
import time

from gi.repository import GLib, Gdk, Gtk

from .. import dialogs, memory


class LockMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ============================================================= lock/quit
    def toggle_lock(self):
        if self._any_unlocked():
            self.lock()
        elif self.db_path:
            self.present()
            self.unlock_pw.grab_focus()

    def lock(self, force=False):
        """Lock every open database (the whole workspace)."""
        self._remember_position()
        start = self.doc
        for d in self.docs():
            if d.db is None:
                continue
            if d is not self.doc:
                if not d.db.modified:
                    d.db = None
                    self._update_tab(d)
                    continue
                self._switch_to(d)
            if not self._lock_current(force):
                return False
        if start is not self.doc and start.page in self._docs:
            self._switch_to(start)
        self.config.save()  # positions etc. survive even if Velkey is killed while locked
        memory.release()  # drop the decrypted databases now, and give the memory back
        return True

    def _lock_current(self, force=False):
        if self.db is None:
            return True
        if self.db.modified and self.doc.pending and not force:
            r = self._ask_deletions("locking")
            if r == "cancel":
                return False
            if r == "save" and not self.save():
                return False
            if r == "discard" and self.doc.dirty and self.db.path and not self.save(quiet=True):
                return False
        elif self.db.modified:
            if self.config.get("auto_save") and self.db.path:
                self.save(quiet=True)
            elif not force:
                r = dialogs.ask_save(self, "Save changes before locking?")
                if r == "cancel":
                    return False
                if r == "save" and not self.save():
                    return False
            else:
                # forced (screensaver / idle): never lose data silently
                if self.db.path and not self.save(quiet=True):
                    return False
        self.clear_clipboard()
        for w in self.list_toplevels_modal():
            w.destroy()
        self.show_unlock(self.db_path)
        return True

    def list_toplevels_modal(self):
        return [w for w in Gtk.Window.list_toplevels()
                if w is not self and isinstance(w, Gtk.Dialog) and w.get_transient_for() is self]

    def quit_app(self):
        start = self.doc
        for d in self.docs():
            if d.db is not None and d.db.modified:
                self._switch_to(d)
                if not self.confirm_close():
                    return
        if start.page in self._docs:
            self._switch_to(start)
        self.remember_session()
        self.clear_clipboard()
        self.app.quit()

    def remember_session(self):
        """Open tabs, current database, positions and window size -> settings file."""
        if not getattr(self, "_closing", False):
            self._remember_position()
            self._closing = True  # widgets being torn down must not overwrite it
        self.config.data["open_files"] = [d.path for d in self.docs() if d.path]
        if self.db_path:
            self.config.data["last_file"] = self.db_path
        self._save_geometry()  # also writes the settings file

    def _on_delete(self, *_):
        if self.config.get("close_to_tray") and self.app.tray and self.app.tray.ok:
            self.hide()
            return True
        self.quit_app()
        return True

    def _on_state(self, w, ev):
        if ev.changed_mask & Gdk.WindowState.ICONIFIED and ev.new_window_state & Gdk.WindowState.ICONIFIED:
            self._minimized()
        if ev.changed_mask & Gdk.WindowState.MAXIMIZED:
            self.config.data["maximized"] = bool(ev.new_window_state & Gdk.WindowState.MAXIMIZED)
        return False

    def _minimized(self):
        """The main window was minimized (GTK tells us on X11; on KDE Wayland a
        KWin script does, see _kwin_minimized)."""
        if self.config.get("lock_on_minimize") and self._any_unlocked():
            GLib.idle_add(lambda: (self.lock(force=True), False)[1])
        if self.config.get("minimize_to_tray") and self.app.tray and self.app.tray.ok:
            GLib.idle_add(lambda: (self.hide(), False)[1])

    def _kwin_minimized(self, caption):
        title = self.get_title() or ""
        if self.get_visible() and title and caption.startswith(title):  # not a dialog
            self._minimized()

    def _on_configure(self, w, ev):
        if not self.is_maximized():
            self.config.data["window"] = list(self.get_size())
        return False

    def _save_geometry(self):
        self.config.data["pane_groups"] = self.hpaned.get_position()
        h = self.vpaned.get_allocated_height()
        if h > 0 and self.details_box.get_visible():
            self.config.data["pane_details"] = int((h - self.vpaned.get_position()) * 2)
        self.config.data["column_widths"] = {k: c.get_width() for k, (c, r) in self.columns.items() if c.get_width() > 0}
        self.config.save()

    def toggle_visible(self, token=None):
        """Tray click: hide Velkey if it is in front, otherwise bring it up.
        token: Wayland activation token from the tray host; without it KWin's
        focus-stealing prevention may only flash the taskbar entry."""
        if self.get_visible() and self.is_active():
            self.hide()
            return
        self.show()
        self.deiconify()
        if token:
            self.set_startup_id(token)
        self.present()

    def _on_any_event(self, w, ev):
        if ev.type in (Gdk.EventType.KEY_PRESS, Gdk.EventType.BUTTON_PRESS, Gdk.EventType.MOTION_NOTIFY,
                       Gdk.EventType.SCROLL):
            self._last_activity = time.time()
        return False

    def _idle_check(self):
        mins = self.config.get("lock_idle_minutes")
        if mins and self._any_unlocked() and time.time() - self._last_activity > mins * 60:
            self.lock(force=True)
        return True

    def on_screensaver(self, active):
        if active and self.config.get("lock_on_screensaver") and self._any_unlocked():
            self.lock(force=True)
