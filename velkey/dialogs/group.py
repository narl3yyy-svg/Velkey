"""Group editor."""
import datetime

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from .. import kdbx
from .common import fmt_dt, grid, key_label, parse_local_dt, text_view, tv_text
from .fields import PLACEHOLDER_HELP
from .icons import icon_button


# ---------------------------------------------------------------------------
# group editor
# ---------------------------------------------------------------------------
class GroupDialog(Gtk.Dialog):
    def __init__(self, parent, group, is_new=False):
        super().__init__(title="Add Group" if is_new else "Edit Group", transient_for=parent, modal=True)
        self.group = group
        self.set_default_size(520, 460)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok = self.add_button("OK", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        nb = Gtk.Notebook()
        g = grid()
        g.attach(key_label("Name"), 0, 0, 1, 1)
        row = Gtk.Box(spacing=8)
        self.name_e = Gtk.Entry()
        self.name_e.set_text(group.name)
        self.name_e.set_hexpand(True)
        self.name_e.set_activates_default(True)
        self.icon_btn = icon_button(group.db, group.icon_id, group.custom_icon_uuid)
        row.pack_start(self.name_e, True, True, 0)
        row.pack_start(self.icon_btn, False, False, 0)
        g.attach(row, 1, 0, 1, 1)
        nl = key_label("Notes")
        nl.set_valign(Gtk.Align.START)
        g.attach(nl, 0, 1, 1, 1)
        sw, self.notes_tv = text_view(group.notes)
        sw.set_vexpand(True)
        g.attach(sw, 1, 1, 1, 1)
        g.attach(key_label("Expires"), 0, 2, 1, 1)
        erow = Gtk.Box(spacing=8)
        self.exp_cb = Gtk.CheckButton()
        self.exp_cb.set_active(group.expires)
        self.exp_e = Gtk.Entry()
        self.exp_e.set_text(fmt_dt(group.expiry_time if group.expires else kdbx.now_utc() + datetime.timedelta(days=365)))
        self.exp_e.set_sensitive(group.expires)
        self.exp_cb.connect("toggled", lambda c: self.exp_e.set_sensitive(c.get_active()))
        erow.pack_start(self.exp_cb, False, False, 0)
        erow.pack_start(self.exp_e, True, True, 0)
        g.attach(erow, 1, 2, 1, 1)
        nb.append_page(g, Gtk.Label(label="General"))

        g2 = grid()
        g2.attach(key_label("Auto-Type"), 0, 0, 1, 1)
        self.at_combo = self._tri_combo(group.autotype_enabled)
        g2.attach(self.at_combo, 1, 0, 1, 1)
        g2.attach(key_label("Searching"), 0, 1, 1, 1)
        self.search_combo = self._tri_combo(group.searching_enabled)
        g2.attach(self.search_combo, 1, 1, 1, 1)
        self.inherit = Gtk.RadioButton.new_with_label(None, "Inherit default auto-type sequence from parent")
        self.custom = Gtk.RadioButton.new_with_label_from_widget(self.inherit, "Override default sequence:")
        g2.attach(self.inherit, 0, 2, 2, 1)
        g2.attach(self.custom, 0, 3, 2, 1)
        self.seq = Gtk.Entry()
        self.seq.set_hexpand(True)
        self.seq.set_text(group.default_sequence or group.effective_sequence())
        self.custom.set_active(bool(group.default_sequence))
        self.seq.set_sensitive(bool(group.default_sequence))
        self.custom.connect("toggled", lambda r: self.seq.set_sensitive(r.get_active()))
        g2.attach(self.seq, 0, 4, 2, 1)
        hint = Gtk.Label(label=PLACEHOLDER_HELP, xalign=0)
        hint.get_style_context().add_class("dim")
        hint.get_style_context().add_class("mono")
        g2.attach(hint, 0, 5, 2, 1)
        nb.append_page(g2, Gtk.Label(label="Behavior"))
        self.get_content_area().pack_start(nb, True, True, 0)
        self.show_all()

    @staticmethod
    def _tri_combo(val):
        c = Gtk.ComboBoxText()
        c.append("null", "Inherit from parent group")
        c.append("true", "Enabled")
        c.append("false", "Disabled")
        c.set_active_id("null" if val is None else ("true" if val else "false"))
        c.set_hexpand(True)
        return c

    def apply(self):
        g = self.group
        g.name = self.name_e.get_text().strip() or "New Group"
        g.notes = tv_text(self.notes_tv)
        g.icon_id, g.custom_icon_uuid = self.icon_btn.state
        d = parse_local_dt(self.exp_e.get_text()) if self.exp_cb.get_active() else None
        g.set_expiry(self.exp_cb.get_active() and d is not None, d)
        tri = {"null": None, "true": True, "false": False}
        g.autotype_enabled = tri[self.at_combo.get_active_id()]
        g.searching_enabled = tri[self.search_combo.get_active_id()]
        g.default_sequence = self.seq.get_text().strip() if self.custom.get_active() else ""
        g.touch()
