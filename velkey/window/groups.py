"""The group tree, including drag and drop."""

from gi.repository import Gtk, Pango

from .. import theme


class GroupsMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ============================================================ groups tree
    def refresh_all(self):
        sel_uuid = self.current_group.uuid if self.current_group else None
        self._suspend_group_sel = True
        self.group_store.clear()
        if self.db is None:
            self._suspend_group_sel = False
            return
        rb = self.db.recycle_bin()

        def add(parent_it, g):
            it = self.group_store.append(parent_it, [g, g.name, theme.node_icon(g),
                                                     Pango.Weight.BOLD if parent_it is None else Pango.Weight.NORMAL])
            for c in g.groups:
                add(it, c)
            return it
        top = self.db.root_group
        add(None, top)

        def expand(model, path, it):
            g = model[it][0]
            if g.expanded or path.get_depth() == 1:
                self.group_view.expand_row(path, False)
            return False
        self.group_store.foreach(expand)
        self._suspend_group_sel = False
        if self.filter_mode is None and sel_uuid:
            if not self._select_group_uuid(sel_uuid):
                self._select_group_uuid(top.uuid)
        else:
            self.refresh_entries()

    def _select_group_uuid(self, uid):
        found = []

        def f(model, path, it):
            if model[it][0].uuid == uid:
                found.append(path)
                return True
            return False
        self.group_store.foreach(f)
        if found:
            self.group_view.expand_to_path(found[0])
            self.group_view.get_selection().select_path(found[0])
            self.group_view.scroll_to_cell(found[0], None, False, 0, 0)
            return True
        return False

    def _set_expanded(self, it, value):
        g = self.group_store[it][0]
        if g.expanded != value:
            g.expanded = value  # not a "real" modification, KeePass does not mark dirty either

    def selected_group(self):
        m, it = self.group_view.get_selection().get_selected()
        return m[it][0] if it else None

    def _on_group_sel(self, sel):
        if self._suspend_group_sel:
            return
        g = self.selected_group()
        if g is not None:
            self.current_group = g
            if self.filter_mode is not None:
                self.filter_mode = None
                self.search.handler_block_by_func(self._on_search)
                self.search.set_text("")
                self.search.handler_unblock_by_func(self._on_search)
                self._apply_column_visibility()
            self.refresh_entries()
        self.update_actions()
        self._remember_position()

    def _group_button(self, view, ev):
        if ev.button == 3 and self.db is not None:
            r = view.get_path_at_pos(int(ev.x), int(ev.y))
            if r:
                view.get_selection().select_path(r[0])
            m = Gtk.Menu()
            self._fill_menu(m, [
                ("Add _Group…", self.add_group),
                ("_Edit Group…", self.edit_group),
                ("_Delete Group", self.delete_group),
                None,
                ("Add _Entry…", self.add_entry),
                None,
                ("Empty _Recycle Bin", self.empty_recycle_bin),
            ])
            m.attach_to_widget(view, None)
            m.show_all()
            m.popup_at_pointer(ev)
            return True
        return False

    # drag & drop
    def _entry_drag_get(self, view, ctx, data, info, t):
        self._drag_items = ("entries", self.selected_entries())
        data.set(data.get_target(), 8, b"entries")

    def _group_drag_get(self, view, ctx, data, info, t):
        g = self.selected_group()
        self._drag_items = ("group", g)
        data.set(data.get_target(), 8, b"group")

    def _group_drag_received(self, view, ctx, x, y, data, info, t):
        view.stop_emission_by_name("drag-data-received")
        r = view.get_dest_row_at_pos(x, y)
        items, self._drag_items = self._drag_items, None
        if not r or not items or self.db is None:
            Gtk.drag_finish(ctx, False, False, t)
            return
        path, pos = r
        target = self.group_store[path][0]
        if items[0] == "entries":
            for e in items[1]:
                if e.parent is None or e.parent.el is not target.el:
                    e.move_to(target)
            ok = bool(items[1])
        else:
            g = items[1]
            ok = g is not None and g.parent is not None and not target.is_descendant_of(g) and \
                (g.parent.el is not target.el)
            if ok:
                g.move_to(target)
        Gtk.drag_finish(ctx, ok, False, t)
        if ok:
            self.changed()
