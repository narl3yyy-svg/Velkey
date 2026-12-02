"""Auto-Type entry selection window."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk, Pango  # noqa: E402

from .. import theme


# ---------------------------------------------------------------------------
# auto-type entry selection
# ---------------------------------------------------------------------------
class AutoTypePicker(Gtk.Window):
    def __init__(self, db, matches, window_title, on_pick):
        super().__init__(title="Auto-Type — Select Entry")
        # Own window group: while another Velkey dialog is open (e.g. Edit Entry)
        # GTK sends input only to that dialog's group, which left this picker
        # frozen: no clicks, no keys, not even its close button.
        self._group = Gtk.WindowGroup()
        self._group.add_window(self)
        self.set_default_size(640, 380)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_icon_name("velkey")
        self.db = db
        self.on_pick = on_pick
        self.matches = matches
        self.all = matches is None
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)
        t = Gtk.Label(xalign=0)
        t.set_markup("<b>Select an entry to auto-type</b>")
        box.pack_start(t, False, False, 0)
        if window_title:
            text = "Target window: " + window_title
        else:
            text = ("The active window could not be detected. Choose an entry; it will be typed into "
                    "the window that regains focus.")
        sub = Gtk.Label(label=text, xalign=0)
        sub.set_line_wrap(True)
        sub.set_max_width_chars(80)
        sub.get_style_context().add_class("dim")
        box.pack_start(sub, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Filter…")
        self.search.connect("search-changed", lambda *_: self._fill())
        self.search.connect("activate", lambda *_: self._choose())
        self.search.connect("key-press-event", self._search_key)
        box.pack_start(self.search, False, False, 0)
        self.store = Gtk.ListStore(object, str, GdkPixbuf.Pixbuf, str, str, str)
        self.view = Gtk.TreeView(model=self.store)
        c = Gtk.TreeViewColumn("Title")
        pr = Gtk.CellRendererPixbuf()
        c.pack_start(pr, False)
        c.add_attribute(pr, "pixbuf", 2)
        tr = Gtk.CellRendererText()
        tr.set_property("ellipsize", Pango.EllipsizeMode.END)
        c.pack_start(tr, True)
        c.add_attribute(tr, "text", 1)
        c.set_expand(True)
        self.view.append_column(c)
        for i, title in ((3, "User Name"), (4, "Group")):
            r = Gtk.CellRendererText()
            r.set_property("ellipsize", Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(title, r, text=i)
            col.set_expand(True)
            self.view.append_column(col)
        self.view.connect("row-activated", lambda *_: self._choose())
        sw = Gtk.ScrolledWindow()
        sw.add(self.view)
        sw.set_vexpand(True)
        box.pack_start(sw, True, True, 0)
        bb = Gtk.Box(spacing=8)
        bb.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.destroy())
        ok = Gtk.Button(label="Auto-Type")
        ok.get_style_context().add_class("suggested-action")
        ok.connect("clicked", lambda *_: self._choose())
        bb.pack_start(cancel, False, False, 0)
        bb.pack_start(ok, False, False, 0)
        box.pack_start(bb, False, False, 0)
        self.add(box)
        self.connect("key-press-event", self._key)
        self._fill()
        self.show_all()
        self.present()
        self.search.grab_focus()

    def _source(self):
        if self.all:
            out = []
            for e in self.db.all_entries():
                if e.autotype_enabled:
                    out.append((e, e.effective_sequence()))
            return out
        return self.matches

    def _fill(self):
        terms = self.search.get_text().lower().split()
        self.store.clear()
        for e, seq in self._source():
            if terms and not e.matches(terms):
                continue
            p = e.parent
            self.store.append([(e, seq), e.title, theme.node_icon(e), e.username, p.name if p else "", ""])
        if len(self.store):
            self.view.get_selection().select_path(Gtk.TreePath.new_first())

    def _search_key(self, w, ev):
        if ev.keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            self.view.grab_focus()
            return False
        return False

    def _key(self, w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        return False

    def _choose(self):
        m, it = self.view.get_selection().get_selected()
        if not it:
            return
        e, seq = m[it][0]
        self.destroy()
        self.on_pick(e, seq)
