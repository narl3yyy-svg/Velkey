"""Password health report dialog."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from .. import health


# ---------------------------------------------------------------------------
# password health report
# ---------------------------------------------------------------------------
class HealthDialog(Gtk.Dialog):
    """Sortable list of weak / reused / old / expired / empty passwords.
    The findings live only in this dialog; nothing is written to disk.
    `show_entry(entry)` jumps to an entry; `changed()` is called after an
    entry was excluded from (or put back into) the report."""

    COLS = ("Problem", "Title", "User Name", "Group", "Details")

    def __init__(self, parent, db, config, show_entry, changed):
        super().__init__(title="Password Health Report", transient_for=parent, modal=True)
        self.db, self.config, self.show_entry, self.on_changed = db, config, show_entry, changed
        self.set_default_size(820, 480)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)
        top = Gtk.Box(spacing=8)
        self.summary = Gtk.Label(xalign=0)
        self.summary.set_line_wrap(True)
        top.pack_start(self.summary, True, True, 0)
        top.pack_start(Gtk.Label(label="Old after"), False, False, 0)
        self.age = Gtk.SpinButton.new_with_range(0, 120, 1)
        self.age.set_value(config.get("health_max_age_months", health.DEFAULT_MAX_AGE_MONTHS))
        self.age.set_tooltip_text("Months without a password change. 0 turns the check off.")
        self.age.connect("value-changed", lambda *_: self._age_changed())
        top.pack_start(self.age, False, False, 0)
        top.pack_start(Gtk.Label(label="months"), False, False, 0)
        box.pack_start(top, False, False, 0)
        # entry, problem, title, user, group, details, severity
        self.store = Gtk.ListStore(object, str, str, str, str, str, int)
        self.view = Gtk.TreeView(model=self.store)
        for i, title in enumerate(self.COLS):
            r = Gtk.CellRendererText()
            r.set_property("ellipsize", Pango.EllipsizeMode.END)
            c = Gtk.TreeViewColumn(title, r, text=i + 1)
            c.set_resizable(True)
            c.set_expand(i in (1, 4))
            c.set_sort_column_id(6 if i == 0 else i + 1)
            self.view.append_column(c)
        self.view.connect("row-activated", lambda *_: self._show())
        self.view.get_selection().connect("changed", lambda *_: self._sel_changed())
        sw = Gtk.ScrolledWindow()
        sw.set_shadow_type(Gtk.ShadowType.IN)
        sw.add(self.view)
        box.pack_start(sw, True, True, 0)
        bottom = Gtk.Box(spacing=8)
        note = Gtk.Label(label="Checked on this computer only. The report is never saved.", xalign=0)
        note.get_style_context().add_class("dim")
        bottom.pack_start(note, True, True, 0)
        self.show_btn = Gtk.Button(label="Show Entry")
        self.show_btn.connect("clicked", lambda *_: self._show())
        self.excl_btn = Gtk.Button(label="Exclude from Report")
        self.excl_btn.set_tooltip_text("For a password you know about and keep on purpose. "
                                       "Stored in the entry, like KeePassXC's “Exclude from database reports”.")
        self.excl_btn.connect("clicked", lambda *_: self._exclude())
        self.all_btn = Gtk.CheckButton(label="Show excluded")
        self.all_btn.connect("toggled", lambda *_: self.refresh())
        bottom.pack_start(self.all_btn, False, False, 0)
        bottom.pack_start(self.excl_btn, False, False, 0)
        bottom.pack_start(self.show_btn, False, False, 0)
        box.pack_start(bottom, False, False, 0)
        self.get_content_area().pack_start(box, True, True, 0)
        self.refresh()
        self.show_all()

    def refresh(self):
        incl = self.all_btn.get_active()
        found = health.check(self.db, int(self.age.get_value()), include_excluded=incl)
        self.store.clear()
        for f in found:
            e = f.entry
            g = e.parent
            problem = f.label + (" (excluded)" if incl and health.excluded(e) else "")
            self.store.append([e, problem, e.title, e.username, g.path() if g is not None else "",
                               f.detail, f.severity])
        n = len({id(f.entry.el) for f in found})
        self.summary.set_markup("<b>%s</b>%s" % (
            GLib.markup_escape_text(health.summary(found)),
            "" if not found else GLib.markup_escape_text(" in %d %s" % (n, "entry" if n == 1 else "entries"))))
        self._sel_changed()

    def _selected(self):
        model, it = self.view.get_selection().get_selected()
        return model[it][0] if it is not None else None

    def _sel_changed(self):
        e = self._selected()
        self.show_btn.set_sensitive(e is not None)
        self.excl_btn.set_sensitive(e is not None)
        self.excl_btn.set_label("Include in Report" if e is not None and health.excluded(e) else "Exclude from Report")

    def _age_changed(self):
        self.config.set("health_max_age_months", int(self.age.get_value()))
        self.refresh()

    def _show(self):
        e = self._selected()
        if e is not None:
            self.response(Gtk.ResponseType.CLOSE)
            self.show_entry(e)

    def _exclude(self):
        e = self._selected()
        if e is None:
            return
        health.set_excluded(e, not health.excluded(e))
        self.on_changed()
        self.refresh()
