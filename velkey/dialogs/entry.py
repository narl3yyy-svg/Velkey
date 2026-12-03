"""Entry editor."""
import copy
import datetime
import os
import xml.etree.ElementTree as ET

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gdk, Gtk  # noqa: E402

from .. import autotype, kdbx, otp
from .common import button_column, confirm, error, fmt_dt, grid, key_label, parse_local_dt, password_entry, quality_widget, selected_row, simple_list, text_view, tv_text
from .fields import PLACEHOLDER_HELP, edit_assoc_dialog, edit_field_dialog
from .generator import GeneratorDialog
from .icons import icon_button


# ---------------------------------------------------------------------------
# entry editor
# ---------------------------------------------------------------------------
class EntryDialog(Gtk.Dialog):
    def __init__(self, parent, entry, config, is_new=False):
        super().__init__(title="Add Entry" if is_new else "Edit Entry", transient_for=parent, modal=True)
        self.entry = entry
        self.db = entry.db
        self.config = config
        self.set_default_size(680, 600)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok = self.add_button("OK", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        nb = Gtk.Notebook()
        nb.append_page(self._page_entry(), Gtk.Label(label="Entry"))
        nb.append_page(self._page_advanced(), Gtk.Label(label="Advanced"))
        nb.append_page(self._page_otp(), Gtk.Label(label="OTP"))
        nb.append_page(self._page_autotype(), Gtk.Label(label="Auto-Type"))
        nb.append_page(self._page_history(), Gtk.Label(label="History"))
        nb.append_page(self._page_props(), Gtk.Label(label="Properties"))
        self.get_content_area().pack_start(nb, True, True, 0)
        self.connect("response", self._on_response)
        self.show_all()
        self._sync_repeat(self.pw.get_visibility())
        self.title_e.grab_focus()

    # ---- pages
    def _page_entry(self):
        e = self.entry
        g = grid()
        r = 0
        g.attach(key_label("Title"), 0, r, 1, 1)
        trow = Gtk.Box(spacing=8)
        self.title_e = Gtk.Entry()
        self.title_e.set_text(e.title)
        self.title_e.set_hexpand(True)
        self.title_e.set_activates_default(True)
        self.icon_btn = icon_button(self.db, e.icon_id, e.custom_icon_uuid)
        trow.pack_start(self.title_e, True, True, 0)
        trow.pack_start(self.icon_btn, False, False, 0)
        g.attach(trow, 1, r, 1, 1)
        r += 1
        g.attach(key_label("User name"), 0, r, 1, 1)
        self.user_e = Gtk.Entry()
        self.user_e.set_text(e.username)
        self.user_e.set_activates_default(True)
        g.attach(self.user_e, 1, r, 1, 1)
        r += 1
        g.attach(key_label("Password"), 0, r, 1, 1)
        prow = Gtk.Box(spacing=8)
        self.pw = password_entry(e.password, visible=not self.config.get("hide_passwords"))
        self.pw.set_activates_default(True)
        self.pw._on_vis = self._sync_repeat
        genb = Gtk.Button.new_from_icon_name("system-run-symbolic", Gtk.IconSize.BUTTON)
        genb.set_tooltip_text("Generate password")
        genb.connect("clicked", self._generate)
        prow.pack_start(self.pw, True, True, 0)
        prow.pack_start(genb, False, False, 0)
        g.attach(prow, 1, r, 1, 1)
        r += 1
        self.repeat_lbl = key_label("Repeat")
        g.attach(self.repeat_lbl, 0, r, 1, 1)
        self.repeat = Gtk.Entry()
        self.repeat.set_visibility(False)
        self.repeat.set_text(e.password)
        self.repeat.set_activates_default(True)
        g.attach(self.repeat, 1, r, 1, 1)
        r += 1
        g.attach(key_label("Quality"), 0, r, 1, 1)
        self.quality = quality_widget()
        self.quality.update(e.password)
        self.pw.connect("changed", lambda w: self.quality.update(w.get_text()))
        g.attach(self.quality, 1, r, 1, 1)
        r += 1
        g.attach(key_label("URL"), 0, r, 1, 1)
        self.url_e = Gtk.Entry()
        self.url_e.set_text(e.url)
        self.url_e.set_activates_default(True)
        g.attach(self.url_e, 1, r, 1, 1)
        r += 1
        g.attach(key_label("Tags"), 0, r, 1, 1)
        self.tags_e = Gtk.Entry()
        self.tags_e.set_text(", ".join(e.tags))
        self.tags_e.set_placeholder_text("comma separated")
        g.attach(self.tags_e, 1, r, 1, 1)
        r += 1
        nl = key_label("Notes")
        nl.set_valign(Gtk.Align.START)
        g.attach(nl, 0, r, 1, 1)
        sw, self.notes_tv = text_view(e.notes, height=130)
        sw.set_vexpand(True)
        g.attach(sw, 1, r, 1, 1)
        r += 1
        g.attach(key_label("Expires"), 0, r, 1, 1)
        erow = Gtk.Box(spacing=8)
        self.exp_cb = Gtk.CheckButton()
        self.exp_cb.set_active(e.expires)
        self.exp_e = Gtk.Entry()
        exp = e.expiry_time if e.expires else (kdbx.now_utc() + datetime.timedelta(days=365))
        self.exp_e.set_text(fmt_dt(exp))
        self.exp_e.set_sensitive(e.expires)
        self.exp_cb.connect("toggled", lambda c: self.exp_e.set_sensitive(c.get_active()))
        preset = Gtk.MenuButton(label="Presets")
        menu = Gtk.Menu()
        for label, days in (("1 week", 7), ("2 weeks", 14), ("1 month", 30), ("3 months", 91),
                            ("6 months", 182), ("1 year", 365)):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", self._preset, days)
            menu.append(mi)
        menu.show_all()
        preset.set_popup(menu)
        self.connect("destroy", lambda *_: menu.destroy())  # it holds a handler on this dialog
        erow.pack_start(self.exp_cb, False, False, 0)
        erow.pack_start(self.exp_e, True, True, 0)
        erow.pack_start(preset, False, False, 0)
        g.attach(erow, 1, r, 1, 1)
        return g

    def _preset(self, _mi, days):
        self.exp_cb.set_active(True)
        self.exp_e.set_text(fmt_dt(kdbx.now_utc() + datetime.timedelta(days=days)))

    def _sync_repeat(self, visible):
        self.repeat.set_visible(not visible)
        self.repeat_lbl.set_visible(not visible)
        if visible:
            self.repeat.set_text(self.pw.get_text())

    def _generate(self, *_):
        d = GeneratorDialog(self, self.config)
        if d.run() == Gtk.ResponseType.OK:
            pw = d.result()
            self.pw.set_text(pw)
            self.repeat.set_text(pw)
        d.destroy()

    def _page_advanced(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(18)
        l = Gtk.Label(label="STRING FIELDS", xalign=0)
        l.get_style_context().add_class("section")
        box.pack_start(l, False, False, 0)
        row = Gtk.Box(spacing=10)
        sw, self.fields_view, self.fields_store = simple_list([("Name", False), ("Value", True)])
        self.fields = [list(f) for f in self.entry.custom_fields() if f[0] not in otp.OTP_FIELDS]
        self._fill_fields()
        self.fields_view.connect("row-activated", lambda *_: self._field_edit())
        row.pack_start(sw, True, True, 0)
        row.pack_start(button_column(("Add", self._field_add), ("Edit", self._field_edit),
                                     ("Delete", self._field_del)), False, False, 0)
        box.pack_start(row, True, True, 0)
        l = Gtk.Label(label="ATTACHMENTS", xalign=0)
        l.get_style_context().add_class("section")
        box.pack_start(l, False, False, 8)
        row = Gtk.Box(spacing=10)
        sw, self.att_view, self.att_store = simple_list([("Name", True), ("Size", False)], 120)
        self.attachments = list(self.entry.attachments())
        self._fill_att()
        row.pack_start(sw, True, True, 0)
        row.pack_start(button_column(("Attach…", self._att_add), ("Save…", self._att_save),
                                     ("Delete", self._att_del)), False, False, 0)
        box.pack_start(row, True, True, 0)
        return box

    def _fill_fields(self):
        self.fields_store.clear()
        for f in self.fields:
            self.fields_store.append([f, f[0], "••••••••" if f[2] else f[1].replace("\n", " ")])

    def _field_add(self):
        r = edit_field_dialog(self, existing=[f[0] for f in self.fields])
        if r:
            self.fields.append(list(r))
            self._fill_fields()

    def _field_edit(self):
        m, it = selected_row(self.fields_view)
        if not it:
            return
        f = m[it][0]
        r = edit_field_dialog(self, f[0], f[1], f[2], existing=[x[0] for x in self.fields])
        if r:
            f[:] = list(r)
            self._fill_fields()

    def _field_del(self):
        m, it = selected_row(self.fields_view)
        if it:
            self.fields.remove(m[it][0])
            self._fill_fields()

    def _fill_att(self):
        self.att_store.clear()
        for a in self.attachments:
            n = len(a[1])
            size = "%d B" % n if n < 1024 else ("%.1f KB" % (n / 1024) if n < 1048576 else "%.1f MB" % (n / 1048576))
            self.att_store.append([a, a[0], size])

    def _att_add(self):
        fc = Gtk.FileChooserDialog(title="Attach Files", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Attach", Gtk.ResponseType.OK)
        fc.set_select_multiple(True)
        if fc.run() == Gtk.ResponseType.OK:
            for p in fc.get_filenames():
                try:
                    with open(p, "rb") as f:
                        data = f.read()
                    name = os.path.basename(p)
                    self.attachments = [a for a in self.attachments if a[0] != name]
                    self.attachments.append((name, data))
                except OSError as e:
                    error(self, "Could not read file", str(e))
            self._fill_att()
        fc.destroy()

    def _att_save(self):
        m, it = selected_row(self.att_view)
        if not it:
            return
        name, data = m[it][0]
        fc = Gtk.FileChooserDialog(title="Save Attachment", transient_for=self, action=Gtk.FileChooserAction.SAVE)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        fc.set_current_name(name)
        fc.set_do_overwrite_confirmation(True)
        if fc.run() == Gtk.ResponseType.OK:
            try:
                with open(fc.get_filename(), "wb") as f:
                    f.write(data)
            except OSError as e:
                error(self, "Could not save file", str(e))
        fc.destroy()

    def _att_del(self):
        m, it = selected_row(self.att_view)
        if it:
            self.attachments.remove(m[it][0])
            self._fill_att()

    def _page_otp(self):
        g = grid()
        cfg = otp.from_entry(self.entry)
        intro = Gtk.Label(label="Time-based one-time passwords (TOTP). Stored in KeePass 2.47+ format, "
                                "so codes also work in KeePass, KeePassXC and mobile apps.", xalign=0)
        intro.set_line_wrap(True)
        intro.set_max_width_chars(60)
        intro.get_style_context().add_class("dim")
        g.attach(intro, 0, 0, 2, 1)
        g.attach(key_label("Secret"), 0, 1, 1, 1)
        self.otp_secret = password_entry("", "Base32 secret or otpauth:// URI", visible=False)
        self.otp_secret.set_hexpand(True)
        existing = ""
        if self.entry.get("TimeOtp-Secret-Base32"):
            existing = self.entry.get("TimeOtp-Secret-Base32")
        elif self.entry.get("otp"):
            existing = self.entry.get("otp")
        elif cfg is not None:
            import base64
            existing = base64.b32encode(cfg.secret).decode().rstrip("=")
        self.otp_secret.set_text(existing)
        g.attach(self.otp_secret, 1, 1, 1, 1)
        g.attach(key_label("Digits"), 0, 2, 1, 1)
        self.otp_digits = Gtk.SpinButton.new_with_range(6, 10, 1)
        self.otp_digits.set_value(cfg.digits if cfg else 6)
        self.otp_digits.set_halign(Gtk.Align.START)
        g.attach(self.otp_digits, 1, 2, 1, 1)
        g.attach(key_label("Period (seconds)"), 0, 3, 1, 1)
        self.otp_period = Gtk.SpinButton.new_with_range(5, 600, 5)
        self.otp_period.set_value(cfg.period if cfg else 30)
        self.otp_period.set_halign(Gtk.Align.START)
        g.attach(self.otp_period, 1, 3, 1, 1)
        g.attach(key_label("Algorithm"), 0, 4, 1, 1)
        self.otp_algo = Gtk.ComboBoxText()
        for a in ("SHA1", "SHA256", "SHA512"):
            self.otp_algo.append(a, a)
        self.otp_algo.set_active_id(cfg.algo if cfg else "SHA1")
        self.otp_algo.set_halign(Gtk.Align.START)
        g.attach(self.otp_algo, 1, 4, 1, 1)
        g.attach(key_label("Current code"), 0, 5, 1, 1)
        self.otp_preview = Gtk.Label(xalign=0)
        self.otp_preview.get_style_context().add_class("otp-code")
        self.otp_preview.set_selectable(True)
        g.attach(self.otp_preview, 1, 5, 1, 1)
        for w in (self.otp_secret, self.otp_digits, self.otp_period):
            w.connect("changed", lambda *_: self._otp_tick())
        self.otp_algo.connect("changed", lambda *_: self._otp_tick())
        self._otp_timer = GLib.timeout_add(1000, self._otp_tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self._otp_timer))
        self._otp_tick()
        return g

    def _otp_cfg(self):
        s = self.otp_secret.get_text().strip()
        if not s:
            return None
        if otp.looks_like_code(s):
            raise ValueError("code, not secret")
        if s.lower().startswith("otpauth://"):
            return otp.parse_uri(s)
        return otp.OtpConfig(otp.b32decode(s), int(self.otp_digits.get_value()),
                             int(self.otp_period.get_value()), self.otp_algo.get_active_id() or "SHA1")

    def _otp_tick(self):
        try:
            c = self._otp_cfg()
            if c is None:
                self.otp_preview.set_text("—")
            else:
                self.otp_preview.set_text("%s   (%ds)" % (c.code(), c.remaining()))
        except Exception:
            if otp.looks_like_code(self.otp_secret.get_text()):
                self.otp_preview.set_text("that is a one-time code — paste the setup key instead")
            else:
                self.otp_preview.set_text("invalid secret")
        return True

    def _page_autotype(self):
        e = self.entry
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(18)
        self.at_enabled = Gtk.CheckButton(label="Enable Auto-Type for this entry")
        self.at_enabled.set_active(e.autotype_enabled)
        box.pack_start(self.at_enabled, False, False, 0)
        self.at_inherit = Gtk.RadioButton.new_with_label(None, "Inherit default sequence from the group")
        self.at_custom = Gtk.RadioButton.new_with_label_from_widget(self.at_inherit, "Use custom sequence:")
        box.pack_start(self.at_inherit, False, False, 0)
        box.pack_start(self.at_custom, False, False, 0)
        self.at_seq = Gtk.Entry()
        self.at_seq.set_text(e.autotype_sequence or (e.parent.effective_sequence() if e.parent else autotype.DEFAULT_SEQUENCE))
        self.at_custom.set_active(bool(e.autotype_sequence))
        self.at_seq.set_sensitive(bool(e.autotype_sequence))
        self.at_custom.connect("toggled", lambda r: self.at_seq.set_sensitive(r.get_active()))
        box.pack_start(self.at_seq, False, False, 0)
        hint = Gtk.Label(label=PLACEHOLDER_HELP, xalign=0)
        hint.get_style_context().add_class("dim")
        hint.get_style_context().add_class("mono")
        hint.set_selectable(True)
        box.pack_start(hint, False, False, 0)
        l = Gtk.Label(label="WINDOW ASSOCIATIONS", xalign=0)
        l.get_style_context().add_class("section")
        box.pack_start(l, False, False, 8)
        row = Gtk.Box(spacing=10)
        sw, self.assoc_view, self.assoc_store = simple_list([("Target Window", True), ("Sequence", True)], 120)
        self.assocs = [list(a) for a in e.associations()]
        self._fill_assoc()
        self.assoc_view.connect("row-activated", lambda *_: self._assoc_edit())
        row.pack_start(sw, True, True, 0)
        row.pack_start(button_column(("Add", self._assoc_add), ("Edit", self._assoc_edit),
                                     ("Delete", self._assoc_del)), False, False, 0)
        box.pack_start(row, True, True, 0)
        return box

    def _fill_assoc(self):
        self.assoc_store.clear()
        for a in self.assocs:
            self.assoc_store.append([a, a[0], a[1] or "(default)"])

    def _assoc_add(self):
        r = edit_assoc_dialog(self)
        if r:
            self.assocs.append(list(r))
            self._fill_assoc()

    def _assoc_edit(self):
        m, it = selected_row(self.assoc_view)
        if not it:
            return
        a = m[it][0]
        r = edit_assoc_dialog(self, a[0], a[1])
        if r:
            a[:] = list(r)
            self._fill_assoc()

    def _assoc_del(self):
        m, it = selected_row(self.assoc_view)
        if it:
            self.assocs.remove(m[it][0])
            self._fill_assoc()

    def _page_history(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(18)
        row = Gtk.Box(spacing=10)
        sw, self.hist_view, self.hist_store = simple_list(
            [("Modified", False), ("Title", True), ("User Name", True), ("Password", False)], 300)
        self._fill_hist()
        row.pack_start(sw, True, True, 0)
        row.pack_start(button_column(("Restore", self._hist_restore), ("Delete", self._hist_del)),
                       False, False, 0)
        box.pack_start(row, True, True, 0)
        self.hist_restore = None
        return box

    def _fill_hist(self):
        self.hist_store.clear()
        for h in reversed(self.entry.history()):
            self.hist_store.append([h, fmt_dt(h.modified), h.title, h.username, "••••••••"])

    def _hist_restore(self):
        m, it = selected_row(self.hist_view)
        if not it:
            return
        h = m[it][0]
        if confirm(self, "Restore this version?", "The current state will be saved to the history.", "Restore"):
            self.hist_restore = h
            self.response(Gtk.ResponseType.OK)

    def _hist_del(self):
        m, it = selected_row(self.hist_view)
        if it:
            self.entry.delete_history(m[it][0])
            self._fill_hist()

    def _page_props(self):
        e = self.entry
        g = grid()
        r = 0

        def color_row(label, value):
            nonlocal r
            g.attach(key_label(label), 0, r, 1, 1)
            hb = Gtk.Box(spacing=8)
            cb = Gtk.CheckButton()
            btn = Gtk.ColorButton()
            rgba = Gdk.RGBA()
            if value and rgba.parse(value):
                btn.set_rgba(rgba)
                cb.set_active(True)
            else:
                btn.set_sensitive(False)
            cb.connect("toggled", lambda c: btn.set_sensitive(c.get_active()))
            hb.pack_start(cb, False, False, 0)
            hb.pack_start(btn, False, False, 0)
            g.attach(hb, 1, r, 1, 1)
            r += 1
            return cb, btn
        self.fg = color_row("Text color", e.fg_color)
        self.bg = color_row("Background color", e.bg_color)
        g.attach(key_label("Override URL"), 0, r, 1, 1)
        self.override_url = Gtk.Entry()
        self.override_url.set_text(kdbx._text(e.el, "OverrideURL"))
        self.override_url.set_hexpand(True)
        self.override_url.set_placeholder_text("e.g. cmd://firefox --private-window {URL}")
        g.attach(self.override_url, 1, r, 1, 1)
        r += 1
        import base64
        for label, val in (("UUID", base64.b64decode(e.uuid).hex().upper() if e.uuid else ""),
                           ("Created", fmt_dt(e.created)), ("Modified", fmt_dt(e.modified)),
                           ("Accessed", fmt_dt(e.accessed))):
            g.attach(key_label(label), 0, r, 1, 1)
            v = Gtk.Label(label=val, xalign=0)
            v.set_selectable(True)
            g.attach(v, 1, r, 1, 1)
            r += 1
        return g

    # ---- apply
    def _on_response(self, d, resp):
        if resp != Gtk.ResponseType.OK or self.hist_restore is not None:
            return
        if not self.pw.get_visibility() and self.pw.get_text() != self.repeat.get_text():
            error(self, "Passwords do not match", "Please repeat the password correctly, or show it to skip repeating.")
            self.stop_emission_by_name("response")
            return
        if self.exp_cb.get_active() and parse_local_dt(self.exp_e.get_text()) is None:
            error(self, "Invalid expiry date", "Use the format YYYY-MM-DD HH:MM")
            self.stop_emission_by_name("response")
            return
        try:
            self._otp_cfg()
        except Exception:
            if otp.looks_like_code(self.otp_secret.get_text()):
                error(self, "That is a one-time code, not the secret",
                      "Paste the setup key the website shows next to the QR code (letters A–Z and "
                      "digits 2–7, often labelled “Can't scan the code?”), or the otpauth:// link.")
            else:
                error(self, "Invalid OTP secret", "The secret must be Base32 encoded or an otpauth:// URI.")
            self.stop_emission_by_name("response")
            return

    def apply(self):
        """Write the dialog state into the entry. Returns True if anything changed."""
        e = self.entry
        if self.hist_restore is not None:
            e.restore_history(self.hist_restore)
            return True
        before = snapshot(e.el)
        e.title = self.title_e.get_text()
        e.username = self.user_e.get_text()
        e.password = self.pw.get_text()
        e.url = self.url_e.get_text()
        e.notes = tv_text(self.notes_tv)
        e.tags = [t.strip() for t in self.tags_e.get_text().replace(";", ",").split(",") if t.strip()]
        e.icon_id, e.custom_icon_uuid = self.icon_btn.state[0], self.icon_btn.state[1]
        if self.exp_cb.get_active():
            e.set_expiry(True, parse_local_dt(self.exp_e.get_text()))
        else:
            e.set_expiry(False)
        # custom fields (keep OTP fields managed by OTP tab)
        for k, _v, _p in e.custom_fields():
            if k not in otp.OTP_FIELDS:
                e.remove(k)
        for k, v, p in self.fields:
            e.set(k, v, p)
        cur_secret = self.otp_secret.get_text().strip()
        cfg_before = otp.from_entry(e)
        cfg_new = self._otp_cfg()
        changed_otp = (cfg_before is None) != (cfg_new is None) or (
            cfg_new is not None and (cfg_before.secret, cfg_before.digits, cfg_before.period, cfg_before.algo)
            != (cfg_new.secret, cfg_new.digits, cfg_new.period, cfg_new.algo))
        if changed_otp:
            otp.store(e, cur_secret, int(self.otp_digits.get_value()), int(self.otp_period.get_value()),
                      self.otp_algo.get_active_id() or "SHA1")
        if [list(a) for a in e.attachments()] != [list(a) for a in self.attachments]:
            e.set_attachments(self.attachments)
        e.autotype_enabled = self.at_enabled.get_active()
        e.autotype_sequence = self.at_seq.get_text().strip() if self.at_custom.get_active() else ""
        e.set_associations([tuple(a) for a in self.assocs])
        fg = self.fg[1].get_rgba() if self.fg[0].get_active() else None
        bg = self.bg[1].get_rgba() if self.bg[0].get_active() else None

        def hexc(c):
            return "#%02X%02X%02X" % (int(c.red * 255), int(c.green * 255), int(c.blue * 255)) if c else ""
        e.set_colors(hexc(fg), hexc(bg))
        kdbx._set_text(e.el, "OverrideURL", self.override_url.get_text())
        after = snapshot(e.el)
        if ET.tostring(before) != ET.tostring(after):
            push_history(e, before)
            e.touch()
            return True
        return False


def snapshot(el):
    s = copy.deepcopy(el)
    h = s.find("History")
    if h is not None:
        s.remove(h)
    return s


def push_history(entry, snap):
    h = entry.el.find("History")
    if h is None:
        h = ET.SubElement(entry.el, "History")
    h.append(snap)
    entry.trim_history()
