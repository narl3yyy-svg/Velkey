"""Options dialog and the hot key recorder button."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gdk, Gtk  # noqa: E402

from .. import autotype
from .common import grid, key_label


# ---------------------------------------------------------------------------
# options
# ---------------------------------------------------------------------------
class HotkeyButton(Gtk.Box):
    """Click, then press the key combination to use as the global hot key."""
    DEFAULT = "Ctrl+Alt+Shift+Z"

    def __init__(self, spec, hotkey=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.spec = spec
        self.hotkey = hotkey
        self.recording = False
        self.btn = Gtk.Button()
        self.btn.set_hexpand(True)
        self.btn.set_tooltip_text("Click, then press the new key combination")
        self.lbl = Gtk.Label()
        self.btn.add(self.lbl)
        self.btn.connect("clicked", lambda *_: self._start())
        self.btn.connect("key-press-event", self._key)
        self.btn.connect("focus-out-event", lambda *_: self._stop())
        reset = Gtk.Button.new_from_icon_name("edit-undo-symbolic", Gtk.IconSize.BUTTON)
        reset.set_tooltip_text("Reset to %s" % self.DEFAULT)
        reset.connect("clicked", lambda *_: self._set(self.DEFAULT))
        self.hint = Gtk.Label(xalign=0)
        self.hint.get_style_context().add_class("dim")
        row = Gtk.Box(spacing=8)
        row.pack_start(self.btn, True, True, 0)
        row.pack_start(reset, False, False, 0)
        self.pack_start(row, False, False, 0)
        self.pack_start(self.hint, False, False, 0)
        self.connect("destroy", lambda *_: self._stop())
        self._render()

    def _render(self):
        if self.recording:
            self.lbl.set_markup("<i>Press the new shortcut…  (Esc to cancel)</i>")
        else:
            self.lbl.set_markup("<b>%s</b>" % GLib.markup_escape_text(self.spec.replace("+", " + ")))

    def _start(self):
        if self.recording:
            return
        self.recording = True
        if self.hotkey:
            self.hotkey.block(True)  # so the current shortcut can be pressed again
        self.btn.grab_focus()
        self._render()

    def _stop(self):
        if self.recording:
            self.recording = False
            if self.hotkey:
                self.hotkey.block(False)
            self._render()
        return False

    def _set(self, spec):
        self.spec = spec
        self.hint.set_text("")
        self._stop()
        self._render()

    def _key(self, w, ev):
        if not self.recording:
            return False
        if ev.keyval == Gdk.KEY_Escape and not (ev.state & Gdk.ModifierType.MODIFIER_MASK & ~Gdk.ModifierType.MOD2_MASK):
            self._stop()
            return True
        spec = autotype.hotkey_from_event(ev)
        if spec is None:
            return True  # only modifiers so far: keep waiting
        if not autotype.hotkey_valid(spec):
            self.hint.set_text("Use at least one of Ctrl, Alt, Shift or Meta together with a key.")
            return True
        self._set(spec)
        return True


class OptionsDialog(Gtk.Dialog):
    def __init__(self, parent, config, hotkey_status="", hotkey=None):
        super().__init__(title="Options", transient_for=parent, modal=True)
        self.hotkey = hotkey
        self.config = config
        self.set_default_size(560, 480)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok = self.add_button("OK", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        self.w = {}
        nb = Gtk.Notebook()

        def page(title, rows):
            g = grid()
            for i, row in enumerate(rows):
                kind, key, label = row[:3]
                if kind == "check":
                    cb = Gtk.CheckButton(label=label)
                    cb.set_active(bool(config.get(key)))
                    g.attach(cb, 0, i, 2, 1)
                    self.w[key] = cb
                elif kind == "spin":
                    lo, hi, suffix = row[3], row[4], row[5]
                    g.attach(key_label(label), 0, i, 1, 1)
                    hb = Gtk.Box(spacing=8)
                    sp = Gtk.SpinButton.new_with_range(lo, hi, 1)
                    sp.set_value(config.get(key))
                    hb.pack_start(sp, False, False, 0)
                    l = Gtk.Label(label=suffix)
                    l.get_style_context().add_class("dim")
                    hb.pack_start(l, False, False, 0)
                    g.attach(hb, 1, i, 1, 1)
                    self.w[key] = sp
                elif kind == "hotkey":
                    g.attach(key_label(label), 0, i, 1, 1)
                    hb = HotkeyButton(config.get(key), self.hotkey)
                    g.attach(hb, 1, i, 1, 1)
                    self.w[key] = hb
                elif kind == "entry":
                    g.attach(key_label(label), 0, i, 1, 1)
                    en = Gtk.Entry()
                    en.set_text(config.get(key))
                    en.set_hexpand(True)
                    g.attach(en, 1, i, 1, 1)
                    self.w[key] = en
                elif kind == "color":
                    g.attach(key_label(label), 0, i, 1, 1)
                    cb = Gtk.ColorButton()
                    rgba = Gdk.RGBA()
                    rgba.parse(config.get(key))
                    cb.set_rgba(rgba)
                    cb.set_halign(Gtk.Align.START)
                    g.attach(cb, 1, i, 1, 1)
                    self.w[key] = cb
                elif kind == "label":
                    l = Gtk.Label(label=label, xalign=0)
                    l.set_line_wrap(True)
                    l.get_style_context().add_class("dim")
                    g.attach(l, 0, i, 2, 1)
            nb.append_page(g, Gtk.Label(label=title))

        page("Security", [
            ("spin", "clipboard_timeout", "Clear clipboard after", 0, 3600, "seconds (0 = never)"),
            ("check", "back_after_copy", "After copying, switch back to the window I was using (Velkey goes behind it)"),
            ("spin", "lock_idle_minutes", "Lock after inactivity", 0, 1440, "minutes (0 = never)"),
            ("check", "lock_on_screensaver", "Lock when the session is locked / screensaver starts"),
            ("check", "lock_on_minimize", "Lock when the window is minimized"),
        ])
        page("Interface", [
            ("check", "show_tray", "Show icon in system tray"),
            ("check", "minimize_to_tray", "Minimize to tray instead of taskbar"),
            ("check", "close_to_tray", "Close button minimizes to tray (keeps global Auto-Type running)"),
            ("check", "start_minimized", "Start minimized"),
            ("check", "hide_passwords", "Hide passwords behind asterisks"),
            ("check", "hide_usernames", "Hide user names behind asterisks"),
            ("check", "show_otp_column", "Show OTP column in entry list"),
            ("color", "accent", "Accent color"),
        ])
        page("Auto-Type", [
            ("hotkey", "autotype_hotkey", "Global hot key"),
            ("label", "", "Click the button and press the key combination you want. "
                          "Backend: %s." % hotkey_status),
            ("spin", "autotype_delay", "Delay between keystrokes", 0, 1000, "ms"),
            ("check", "autotype_match_url", "Also match an entry by its URL / domain (e.g. google.com ↔ “Google — Firefox”)"),
            ("check", "autotype_require_match", "Only type into a window that matches the entry (recommended)"),
            ("check", "autotype_strict_host", "Strict address match: the page must be on the entry's exact host or below it (login.example.com fits example.com, not the other way round)"),
            ("check", "autotype_password_field_only", "Only type the password into a password box (in apps that report their fields)"),
            ("check", "autotype_paste_unknown", "Paste characters my keyboard layout cannot type (é, ß, ¼…) through the clipboard"),
            ("check", "autotype_always_show_dialog", "Always show the entry selection dialog"),
            ("check", "autotype_minimize_after", "Minimize Velkey after Auto-Type from the main window"),
        ])
        page("Files", [
            ("check", "open_last", "Remember and open the last used database on startup"),
            ("check", "backup_on_save", "Keep a backup copy (.bak) of the previous file version when saving"),
            ("check", "autosave_entries", "Save automatically when I add or edit an entry (deletions wait for Save)"),
            ("check", "auto_save", "Automatically save after every other change too (except deletions)"),
        ])
        self.get_content_area().pack_start(nb, True, True, 0)
        self.show_all()

    def apply(self):
        for key, w in self.w.items():
            if isinstance(w, HotkeyButton):
                self.config.data[key] = w.spec
            elif isinstance(w, Gtk.CheckButton):
                self.config.data[key] = w.get_active()
            elif isinstance(w, Gtk.SpinButton):
                self.config.data[key] = int(w.get_value())
            elif isinstance(w, Gtk.ColorButton):
                c = w.get_rgba()
                self.config.data[key] = "#%02x%02x%02x" % (int(c.red * 255), int(c.green * 255), int(c.blue * 255))
            elif isinstance(w, Gtk.Entry):
                self.config.data[key] = w.get_text().strip()
        self.config.save()
