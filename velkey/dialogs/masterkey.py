"""Master key: password / key file / hardware key prompts and editor."""
import os

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from .. import hwkey, kdbx
from .common import confirm, error, grid, key_label, make_dialog, message, password_entry, quality_widget


# ---------------------------------------------------------------------------
# master key / new database
# ---------------------------------------------------------------------------
def ask_master_password(parent, title, text):
    """A single masked password field. Returns the text, or None if cancelled."""
    d = make_dialog(parent, title, "OK", width=460)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.set_border_width(14)
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.set_line_wrap(True)
    lbl.get_style_context().add_class("dim")
    box.pack_start(lbl, False, False, 0)
    pw = password_entry(placeholder="Master password")
    pw.set_activates_default(True)
    box.pack_start(pw, False, False, 0)
    d.get_content_area().add(box)
    d.show_all()
    pw.grab_focus()
    res = pw.get_text() if d.run() == Gtk.ResponseType.OK else None
    d.destroy()
    return res


def hwkey_combo(slot=0):
    """'None' / 'YubiKey slot 1' / 'YubiKey slot 2'. Use hwkey_slot() to read it."""
    c = Gtk.ComboBoxText()
    c.append("0", "None")
    for n in hwkey.SLOTS:
        c.append(str(n), "YubiKey slot %d (experimental)" % n)
    c.set_active_id(str(slot or 0))
    c.set_tooltip_text("HMAC-SHA1 challenge-response, compatible with KeePassXC. "
                       "Uses ykchalresp or ykman.")
    return c


def hwkey_slot(combo):
    try:
        return int(combo.get_active_id() or 0)
    except ValueError:
        return 0


def ask_key(parent, path, error_text=""):
    """Ask for the password / key file / hardware key slot of `path`.
    Returns (pw, kf, slot) or None; slot 0 means no hardware key."""
    d = make_dialog(parent, "Open “%s”" % os.path.basename(path), "Open", width=460)
    g = grid()
    g.attach(key_label("Password"), 0, 0, 1, 1)
    pw = password_entry()
    pw.set_hexpand(True)
    pw.set_activates_default(True)
    g.attach(pw, 1, 0, 1, 1)
    g.attach(key_label("Key file"), 0, 1, 1, 1)
    krow = Gtk.Box(spacing=6)
    kf = Gtk.Entry()
    kf.set_placeholder_text("optional")
    kf.set_hexpand(True)
    br = Gtk.Button(label="Browse…")

    def browse(*_):
        fc = Gtk.FileChooserDialog(title="Select Key File", transient_for=d, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK)
        if fc.run() == Gtk.ResponseType.OK:
            kf.set_text(fc.get_filename())
        fc.destroy()
    br.connect("clicked", browse)
    krow.pack_start(kf, True, True, 0)
    krow.pack_start(br, False, False, 0)
    g.attach(krow, 1, 1, 1, 1)
    hw = hwkey_combo()
    if hwkey.available():
        g.attach(key_label("Hardware key"), 0, 2, 1, 1)
        g.attach(hw, 1, 2, 1, 1)
    err = Gtk.Label(label=error_text, xalign=0)
    err.get_style_context().add_class("error")
    g.attach(err, 0, 3, 2, 1)
    d.get_content_area().add(g)
    d.show_all()
    pw.grab_focus()
    r = d.run()
    res = (pw.get_text(), kf.get_text().strip() or None, hwkey_slot(hw)) if r == Gtk.ResponseType.OK else None
    d.destroy()
    return res


class MasterKeyDialog(Gtk.Dialog):
    def __init__(self, parent, title="Change Master Key", intro=None, hardware_key=True, slot=0):
        super().__init__(title=title, transient_for=parent, modal=True)
        self.set_default_size(520, -1)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok = self.add_button("OK", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        g = grid()
        r = 0
        if intro:
            l = Gtk.Label(label=intro, xalign=0)
            l.set_line_wrap(True)
            l.get_style_context().add_class("dim")
            g.attach(l, 0, r, 2, 1)
            r += 1
        self.use_pw = Gtk.CheckButton(label="Master password")
        self.use_pw.set_active(True)
        g.attach(self.use_pw, 0, r, 2, 1)
        r += 1
        g.attach(key_label("Password"), 0, r, 1, 1)
        self.pw = password_entry()
        self.pw.set_hexpand(True)
        self.pw.set_activates_default(True)
        self.pw._on_vis = lambda v: (self.repeat.set_visible(not v), self.rl.set_visible(not v))
        g.attach(self.pw, 1, r, 1, 1)
        r += 1
        self.rl = key_label("Repeat")
        g.attach(self.rl, 0, r, 1, 1)
        self.repeat = Gtk.Entry()
        self.repeat.set_visibility(False)
        self.repeat.set_activates_default(True)
        g.attach(self.repeat, 1, r, 1, 1)
        r += 1
        g.attach(key_label("Quality"), 0, r, 1, 1)
        q = quality_widget()
        self.pw.connect("changed", lambda w: q.update(w.get_text()))
        g.attach(q, 1, r, 1, 1)
        r += 1
        self.use_kf = Gtk.CheckButton(label="Key file")
        g.attach(self.use_kf, 0, r, 2, 1)
        r += 1
        krow = Gtk.Box(spacing=6)
        self.kf = Gtk.Entry()
        self.kf.set_hexpand(True)
        self.kf.set_placeholder_text("path to key file")
        self.kf.connect("changed", lambda e: self.use_kf.set_active(bool(e.get_text())))
        br = Gtk.Button(label="Browse…")
        br.connect("clicked", self._browse)
        cr = Gtk.Button(label="Create…")
        cr.connect("clicked", self._create)
        krow.pack_start(self.kf, True, True, 0)
        krow.pack_start(br, False, False, 0)
        krow.pack_start(cr, False, False, 0)
        g.attach(krow, 0, r, 2, 1)
        r += 1
        self.hw = hwkey_combo(slot)
        if hardware_key and hwkey.available():
            g.attach(key_label("Hardware key"), 0, r, 1, 1)
            g.attach(self.hw, 1, r, 1, 1)
            r += 1
            note = Gtk.Label(label="Experimental: also needs the YubiKey every time the database is opened. "
                                   "Program a second key with the same secret as a backup.", xalign=0)
            note.set_line_wrap(True)
            note.get_style_context().add_class("dim")
            g.attach(note, 0, r, 2, 1)
            r += 1
        self.slot = 0
        self.err = Gtk.Label(xalign=0)
        self.err.get_style_context().add_class("error")
        g.attach(self.err, 0, r, 2, 1)
        self.get_content_area().add(g)
        self.show_all()
        self.pw.grab_focus()

    def _browse(self, *_):
        fc = Gtk.FileChooserDialog(title="Select Key File", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK)
        if fc.run() == Gtk.ResponseType.OK:
            self.kf.set_text(fc.get_filename())
        fc.destroy()

    def _create(self, *_):
        fc = Gtk.FileChooserDialog(title="Create Key File", transient_for=self, action=Gtk.FileChooserAction.SAVE)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Create", Gtk.ResponseType.OK)
        fc.set_current_name("Database.keyx")
        fc.set_do_overwrite_confirmation(True)
        if fc.run() == Gtk.ResponseType.OK:
            p = fc.get_filename()
            try:
                kdbx.create_keyfile(p)
                self.kf.set_text(p)
                message(self, "Key file created",
                        "Keep a backup of this key file somewhere safe. Without it the database cannot be opened.")
            except OSError as e:
                error(self, "Could not create key file", str(e))
        fc.destroy()

    def get_result(self):
        """Loop until valid; returns (password or None, keyfile or None) or None if cancelled.
        The chosen hardware key slot (0 = none) is in self.slot afterwards."""
        while True:
            if self.run() != Gtk.ResponseType.OK:
                return None
            pw = self.pw.get_text() if self.use_pw.get_active() else None
            kf = self.kf.get_text().strip() if self.use_kf.get_active() else None
            if self.use_pw.get_active() and not self.pw.get_visibility() and pw != self.repeat.get_text():
                self.err.set_text("The passwords do not match.")
                continue
            if not pw and not kf:
                self.err.set_text("Enter a password and/or choose a key file.")
                continue
            if kf and not os.path.isfile(kf):
                self.err.set_text("The key file does not exist.")
                continue
            if pw == "" and not kf:
                self.err.set_text("The password is empty.")
                continue
            if pw is not None and pw == "" and kf:
                pw = None
            self.slot = hwkey_slot(self.hw) if self.hw.get_parent() is not None else 0
            if pw is not None and len(pw) < 8 and not confirm(
                    self, "Weak master password", "Your master password is very short. Use it anyway?", "Use it"):
                continue
            return pw, kf
