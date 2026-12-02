"""Adding, editing and deleting entries and groups."""

from gi.repository import Gtk

from .. import dialogs, kdbx, theme
from .common import C_OBJ


class EditMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ================================================================ edit
    def add_entry(self):
        if self.db is None:
            return
        g = self.current_group if (self.current_group is not None and self.filter_mode is None) else self.db.root_group
        e = g.add_entry()
        e.username = self.db.meta_get("DefaultUserName")
        e.password = dialogs.generate_password(self.config.get("gen"))
        d = dialogs.EntryDialog(self, e, self.config, is_new=True)
        r = d.run()
        if r == Gtk.ResponseType.OK:
            d.apply()
            e.el.find("History").clear() if e.el.find("History") is not None else None
            d.destroy()
            self.changed()
            self._select_entry_el(e.el)
            self._autosave_entry()
        else:
            d.destroy()
            g.el.remove(e.el)
            self.db.invalidate()
            self.refresh_entries()

    def _select_entry_el(self, el):
        for row in self.entry_store:
            if row[C_OBJ].el is el:
                sel = self.entry_view.get_selection()
                sel.unselect_all()
                sel.select_iter(row.iter)
                self.entry_view.scroll_to_cell(row.path, None, False, 0, 0)
                break

    def edit_entry(self):
        e = self.selected_entry()
        if e is None:
            return
        d = dialogs.EntryDialog(self, e, self.config)
        r = d.run()
        if r == Gtk.ResponseType.OK:
            changed = d.apply()
            d.destroy()
            theme.clear_cache()
            if changed:
                self.changed()
                self._select_entry_el(e.el)
                self._autosave_entry()
        else:
            d.destroy()
            if self.db.modified:
                self.update_title()

    def duplicate_entry(self):
        sel = self.selected_entries()
        if not sel:
            return
        last = None
        for e in sel:
            last = e.duplicate()
        self.changed()
        if last:
            self._select_entry_el(last.el)
        self._autosave_entry()

    def delete_entries(self):
        sel = self.selected_entries()
        if not sel or self.db is None:
            return
        rb = self.db.recycle_bin()
        rb_enabled = kdbx._bool(self.db.meta_get("RecycleBinEnabled", "True"), True)
        in_rb = rb is not None and all(e.parent and e.parent.is_descendant_of(rb) for e in sel)
        what = ("“%s”" % sel[0].title) if len(sel) == 1 else "%d entries" % len(sel)
        log = kdbx.ChangeLog(self.db)
        if rb_enabled and not in_rb:
            if not dialogs.confirm(self, "Move %s to the recycle bin?" % what, None, "Move to Recycle Bin"):
                return
            rb = log.recycle_bin()
            for e in sel:
                log.move(e, rb)
        else:
            if not dialogs.confirm(self, "Permanently delete %s?" % what,
                                   "It is not saved until you press Ctrl+S, and Ctrl+Z brings it back until then.",
                                   "Delete", destructive=True):
                return
            for e in sel:
                log.remove(e)
        self._deleted(log, what)

    def add_group(self):
        if self.db is None:
            return
        parent = self.selected_group() or self.db.root_group
        g = parent.add_group("New Group")
        d = dialogs.GroupDialog(self, g, is_new=True)
        if d.run() == Gtk.ResponseType.OK:
            d.apply()
            d.destroy()
            self.current_group = g
            self.changed()
        else:
            d.destroy()
            parent.el.remove(g.el)
            self.db.invalidate()

    def edit_group(self):
        g = self.selected_group()
        if g is None:
            return
        d = dialogs.GroupDialog(self, g)
        if d.run() == Gtk.ResponseType.OK:
            d.apply()
            theme.clear_cache()
            self.changed()
        d.destroy()

    def delete_group(self):
        g = self.selected_group()
        if g is None or self.db is None:
            return
        if g.parent is None:
            dialogs.error(self, "The root group cannot be deleted.")
            return
        rb = self.db.recycle_bin()
        rb_enabled = kdbx._bool(self.db.meta_get("RecycleBinEnabled", "True"), True)
        in_rb = rb is not None and g.is_descendant_of(rb)
        n = len(self.db.all_entries(include_recycle=True, group=g))
        log = kdbx.ChangeLog(self.db)
        parent = g.parent
        if rb_enabled and not in_rb:
            if not dialogs.confirm(self, "Move group “%s” to the recycle bin?" % g.name,
                                   "It contains %d entries." % n, "Move to Recycle Bin"):
                return
            log.move(g, log.recycle_bin())
        else:
            if not dialogs.confirm(self, "Permanently delete group “%s”?" % g.name,
                                   "It contains %d entries. It is not saved until you press Ctrl+S, and "
                                   "Ctrl+Z brings it back until then." % n, "Delete", destructive=True):
                return
            log.remove(g)
        self.current_group = parent if parent is not None and not in_rb else self.db.root_group
        self._deleted(log, "group “%s”" % g.name)

    def _deleted(self, log, what):
        """A deletion happened: keep it unsaved (and undoable) until Ctrl+S."""
        if not log.ops:
            return
        self.doc.pending.append(log)
        self.changed(deletion=True)
        self.set_status("Deleted %s. Not saved yet: Ctrl+Z to undo, Ctrl+S to save." % what, 10)

    def empty_recycle_bin(self):
        if self.db is None:
            return
        rb = self.db.recycle_bin()
        if rb is None or (not rb.entries and not rb.groups):
            self.set_status("The recycle bin is empty", 3)
            return
        n = len(self.db.all_entries(include_recycle=True, group=rb))
        if not dialogs.confirm(self, "Empty the recycle bin?",
                               "%d entries will be permanently deleted. This cannot be undone." % n,
                               "Empty Recycle Bin", destructive=True):
            return
        log = kdbx.ChangeLog(self.db)
        for c in list(rb.el):
            if c.tag == "Entry":
                log.remove(kdbx.Entry(self.db, c))
            elif c.tag == "Group":
                log.remove(kdbx.Group(self.db, c))
        self._deleted(log, "the recycle bin contents")
