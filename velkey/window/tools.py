"""Database settings, master key, generator, options, shortcuts, about."""

from gi.repository import Gtk

from .. import dialogs, hwkey, theme, touchid
from .common import APP_NAME


class ToolsMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ================================================================ tools
    def database_settings(self):
        if self.db is None:
            return
        d = dialogs.DatabaseSettingsDialog(self, self.db)
        if d.run() == Gtk.ResponseType.OK:
            d.apply()
            self.changed()
        d.destroy()

    def change_master_key(self):
        if self.db is None:
            return
        d = dialogs.MasterKeyDialog(self, slot=self.config.get("hwkey_slots", {}).get(self.db.path, 0))
        res = d.get_result()
        d.destroy()
        if res is None:
            return
        pw, kf = res
        slot = d.slot
        if not self._hwkey_works(slot):
            return
        self.db.set_credentials(pw, kf, hwkey.challenger(slot) if slot else None)
        self.keyfile = kf
        self._remember_hwkey(self.db)
        self.config.add_recent(self.db.path, kf)
        self.changed(refresh=False)
        if self.save(keep_deletions=True):
            if self._touchid_enabled(self.db.path):
                if pw:
                    touchid.store(self.db.path, pw)   # Touch ID now opens it with the new password
                else:
                    self._touchid_disable(self.db.path)
            dialogs.message(self, "Master key changed", "The database has been saved with the new master key.")

    def password_generator(self):
        d = dialogs.GeneratorDialog(self, self.config, use_mode=False)
        d.run()
        d.result()
        d.destroy()

    def options(self):
        hk = self.app.hotkey.backend if self.app.hotkey else "none"
        old_hk = self.config.get("autotype_hotkey")
        if self.app.hotkey and self.app.hotkey.spec != old_hk:
            old_hk = self.app.hotkey.spec  # changed in the desktop's own settings
            self.config.set("autotype_hotkey", old_hk)
        d = dialogs.OptionsDialog(self, self.config, "%s, typing via %s" % (
            hk, getattr(self.app.typer.backend(), "name", "none")), hotkey=self.app.hotkey)
        if d.run() == Gtk.ResponseType.OK:
            d.apply()
            theme.apply(self.config.get("accent"))
            self.app.update_tray()
            if self.config.get("autotype_hotkey") != old_hk:
                self.app.restart_hotkey()
                hk = self.app.hotkey
                if hk.error:
                    dialogs.error(self, "Could not set the global hot key", hk.error)
                else:
                    self.set_status("Global Auto-Type is now %s" % hk.spec, 5)
            self.status_right.set_text(self._hotkey_text())
            self._apply_column_visibility()
            self.refresh_entries()
        d.destroy()

    def show_shortcuts(self):
        rows = [
            ("Ctrl+Alt+Shift+Z", "Global Auto-Type (works in any application)"),
            ("Ctrl+V", "Perform Auto-Type with the selected entry"),
            ("Ctrl+B", "Copy user name"), ("Ctrl+C", "Copy password"), ("Ctrl+T", "Copy TOTP code"),
            ("Ctrl+U", "Open URL"), ("Ctrl+Shift+U", "Copy URL"),
            ("Ctrl+I", "Add entry"), ("Enter", "Edit entry"), ("Ctrl+K", "Duplicate entry"),
            ("Delete", "Delete entry (saved only with Ctrl+S)"), ("Ctrl+Z", "Undo delete"), ("F2", "Edit group"),
            ("Ctrl+F / Ctrl+E", "Search"), ("Ctrl+L", "Lock workspace"), ("Ctrl+S", "Save"),
            ("Ctrl+O", "Open database (new tab)"), ("Ctrl+N", "New database"), ("Ctrl+W", "Close database tab"),
            ("Ctrl+Tab", "Next database tab"), ("Ctrl+Shift+Tab", "Previous database tab"),
            ("Ctrl+G", "Password generator"), ("Ctrl+Q", "Exit"),
            ("Double-click", "User name / password: copy · URL: open · Title: edit"),
        ]
        d = dialogs.make_dialog(self, "Keyboard Shortcuts", ok_label=None, width=520)
        g = dialogs.grid()
        for i, (k, v) in enumerate(rows):
            kl = Gtk.Label(label=k, xalign=1)
            kl.get_style_context().add_class("mono")
            g.attach(kl, 0, i, 1, 1)
            vl = Gtk.Label(label=v, xalign=0)
            vl.get_style_context().add_class("dim")
            g.attach(vl, 1, i, 1, 1)
        d.get_content_area().add(g)
        d.get_widget_for_response(Gtk.ResponseType.CANCEL).set_label("Close")
        d.show_all()
        d.run()
        d.destroy()

    def about(self):
        d = Gtk.AboutDialog(transient_for=self, modal=True)
        d.set_program_name(APP_NAME)
        d.set_version(self.app.version)
        d.set_logo_icon_name("velkey")
        d.set_comments("A fast, native KeePass-compatible password manager for Linux.\n"
                       "Reads and writes KDBX 3.1 / 4.x databases.")
        d.set_license_type(Gtk.License.GPL_3_0)
        d.run()
        d.destroy()
