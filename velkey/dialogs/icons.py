"""Icon picker (standard and custom icons)."""
import os
import xml.etree.ElementTree as ET

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk  # noqa: E402

from .. import kdbx, theme
from .common import confirm, error, message


# ---------------------------------------------------------------------------
# icon picker
# ---------------------------------------------------------------------------
class IconPicker(Gtk.Dialog):
    def __init__(self, parent, db, icon_id, custom_uuid):
        super().__init__(title="Choose Icon", transient_for=parent, modal=True)
        self.db = db
        self.set_default_size(560, -1)  # height: tall enough for every icon (see below)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        b = self.add_button("Select", Gtk.ResponseType.OK)
        b.get_style_context().add_class("suggested-action")
        self.result = (icon_id, custom_uuid)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(14)
        l = Gtk.Label(label="STANDARD ICONS", xalign=0)
        l.get_style_context().add_class("section")
        box.pack_start(l, False, False, 0)
        self.std = Gtk.FlowBox()
        self.std.set_max_children_per_line(14)
        self.std.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.std.set_homogeneous(True)
        self.std.set_activate_on_single_click(False)  # click selects, double-click chooses
        for i, (name, _n) in enumerate(theme.KP_ICONS):
            img = Gtk.Image.new_from_pixbuf(theme.kp_icon(i, 24))
            img.set_tooltip_text(name)
            img._icon = i
            self.std.add(img)
            if i == icon_id and not custom_uuid:
                self.std.select_child(img.get_parent())
        self.std.connect("child-activated", lambda *_: self.response(Gtk.ResponseType.OK))
        self.std.connect("selected-children-changed", self._std_sel)
        box.pack_start(self.std, False, False, 0)
        l = Gtk.Label(label="CUSTOM ICONS", xalign=0)
        l.get_style_context().add_class("section")
        box.pack_start(l, False, False, 6)
        self.cust = Gtk.FlowBox()
        self.cust.set_max_children_per_line(14)
        self.cust.set_min_children_per_line(14)
        self.cust.set_homogeneous(True)      # same compact grid as the standard icons
        self.cust.set_valign(Gtk.Align.START)
        self.cust.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.cust.set_activate_on_single_click(False)  # click selects (e.g. to delete), double-click chooses
        self.cust.connect("child-activated", lambda *_: self.response(Gtk.ResponseType.OK))
        self.cust.connect("selected-children-changed", self._cust_sel)
        self._fill_custom(custom_uuid)
        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        # open showing every custom icon; only scroll when they would not fit on the screen
        sw.set_propagate_natural_height(True)
        sw.set_max_content_height(self._max_icon_area(parent))
        sw.add(self.cust)
        sw.get_style_context().add_class("plain")
        box.pack_start(sw, True, True, 0)
        row = Gtk.Box(spacing=8)
        add = Gtk.Button(label="Add Custom Icon from File…")
        add.connect("clicked", self._add)
        self.del_btn = Gtk.Button(label="Delete Icon")
        self.del_btn.set_tooltip_text("Delete the selected custom icon (Ctrl+Z in the main window brings it back)")
        self.del_btn.connect("clicked", self._delete)
        unused = Gtk.Button(label="Remove Unused Icons…")
        unused.set_tooltip_text("Delete every custom icon that no entry or group uses")
        unused.connect("clicked", self._remove_unused)
        for w in (add, self.del_btn, unused):
            row.pack_start(w, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.get_content_area().add(box)
        self.show_all()
        self._update_delete()

    @staticmethod
    def _max_icon_area(parent):
        """Tallest the custom-icon area may get: the screen minus the rest of the window."""
        try:
            display = Gdk.Display.get_default()
            mon = display.get_monitor_at_window(parent.get_window()) if parent and parent.get_window() \
                else display.get_primary_monitor() or display.get_monitor(0)
            return max(200, mon.get_workarea().height - 420)
        except Exception:
            return 500

    def _fill_custom(self, sel=None):
        for c in self.cust.get_children():
            self.cust.remove(c)
        for uid, data in self.db.custom_icons():
            pb = theme.pixbuf_from_bytes(data, 24)
            if pb is None:
                continue
            img = Gtk.Image.new_from_pixbuf(pb)
            img._uuid = uid
            self.cust.add(img)
            if uid == sel:
                self.cust.select_child(img.get_parent())
        self.cust.show_all()

    def _std_sel(self, fb):
        s = fb.get_selected_children()
        if s:
            self.cust.unselect_all()
            self.result = (s[0].get_child()._icon, "")

    def _cust_sel(self, fb):
        s = fb.get_selected_children()
        if s:
            self.std.unselect_all()
            self.result = (self.result[0], s[0].get_child()._uuid)
        self._update_delete()

    def _selected_custom(self):
        s = self.cust.get_selected_children()
        return s[0].get_child()._uuid if s else None

    def _update_delete(self):
        if hasattr(self, "del_btn"):
            self.del_btn.set_sensitive(self._selected_custom() is not None)

    def _record(self, log, what):
        """Hand the deletion to the main window: unsaved until Ctrl+S, Ctrl+Z undoes it."""
        w = self.get_transient_for()
        while w is not None and not hasattr(w, "_deleted"):
            w = w.get_transient_for()
        if w is not None:
            w._deleted(log, what)
        theme.clear_cache()
        if self.result[1] and self.db.custom_icon(self.result[1]) is None:
            self.result = (self.result[0], "")  # the chosen icon is gone: back to the standard one
        self._fill_custom(self.result[1])
        self._update_delete()

    def _delete(self, *_):
        uid = self._selected_custom()
        if uid is None:
            return
        n_e, n_g = kdbx.icon_usage(self.db, uid)
        users = []
        if n_e:
            users.append("%d %s" % (n_e, "entry" if n_e == 1 else "entries"))
        if n_g:
            users.append("%d %s" % (n_g, "group" if n_g == 1 else "groups"))
        detail = ("It is used by %s, which will show %s standard icon instead. "
                  % (" and ".join(users), "its" if n_e + n_g == 1 else "their")
                  if users else "No entry or group uses it. ")
        if not confirm(self, "Delete this custom icon?",
                       detail + "It is not saved until you press Ctrl+S, and Ctrl+Z in the main window "
                                "brings it back until then.", "Delete", destructive=True):
            return
        log = kdbx.ChangeLog(self.db)
        log.remove_custom_icon(uid)
        self._record(log, "a custom icon")

    def _remove_unused(self, *_):
        uids = kdbx.unused_custom_icons(self.db)
        if not uids:
            message(self, "Every custom icon is in use", "There is nothing to remove.")
            return
        n = len(uids)
        if not confirm(self, "Remove %d unused custom %s?" % (n, "icon" if n == 1 else "icons"),
                       "No entry or group uses %s. It is not saved until you press Ctrl+S, and Ctrl+Z in "
                       "the main window brings %s back until then." % (("it", "it") if n == 1 else ("them", "them")),
                       "Remove", destructive=True):
            return
        log = kdbx.ChangeLog(self.db)
        for uid in uids:
            log.remove_custom_icon(uid)
        self._record(log, "%d unused custom %s" % (n, "icon" if n == 1 else "icons"))

    def _add(self, *_):
        fc = Gtk.FileChooserDialog(title="Choose Icon Image", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("Images")
        for p in ("*.png", "*.ico", "*.jpg", "*.jpeg", "*.svg", "*.gif", "*.bmp"):
            f.add_pattern(p)
        fc.add_filter(f)
        if fc.run() == Gtk.ResponseType.OK:
            path = fc.get_filename()
            try:
                from gi.repository import GdkPixbuf
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 64, 64, True)
                ok, data = pb.save_to_bufferv("png", [], [])
                icons = self.db.meta.find("CustomIcons")
                if icons is None:
                    icons = ET.SubElement(self.db.meta, "CustomIcons")
                ic = ET.SubElement(icons, "Icon")
                uid = kdbx.new_uuid_b64()
                ET.SubElement(ic, "UUID").text = uid
                ET.SubElement(ic, "Data").text = kdbx.b64(bytes(data))
                ET.SubElement(ic, "Name").text = os.path.basename(path)
                ET.SubElement(ic, "LastModificationTime").text = kdbx.fmt_time_iso(kdbx.now_utc())
                self.db.modified = True
                self._fill_custom(uid)
                self.result = (self.result[0], uid)
            except Exception as e:
                error(self, "Could not load image", str(e))
        fc.destroy()


def icon_button(db, icon_id, custom_uuid):
    btn = Gtk.Button()
    btn.get_style_context().add_class("icon-pick")
    btn.state = [icon_id, custom_uuid]
    img = Gtk.Image()
    btn.add(img)

    def refresh():
        pb = theme.custom_icon(db, btn.state[1], 24) if btn.state[1] else None
        img.set_from_pixbuf(pb or theme.kp_icon(btn.state[0], 24))
    refresh()

    def clicked(_b):
        d = IconPicker(btn.get_toplevel(), db, btn.state[0], btn.state[1])
        if d.run() == Gtk.ResponseType.OK:
            btn.state = list(d.result)
        d.destroy()
        if btn.state[1] and db.custom_icon(btn.state[1]) is None:
            btn.state[1] = ""  # its custom icon was deleted in the picker
        refresh()
    btn.connect("clicked", clicked)
    btn.set_tooltip_text("Change icon")
    return btn
