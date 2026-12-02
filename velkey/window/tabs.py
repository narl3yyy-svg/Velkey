"""Database tabs and restoring the previous session's tabs."""
import os
import shutil

from gi.repository import Gtk, Pango

from .. import kdbx
from .common import _Doc


class TabsMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ================================================================= tabs
    def _add_tab(self, doc):
        page = Gtk.Box()
        head = Gtk.Box(spacing=6)
        doc.icon = Gtk.Image.new_from_icon_name("system-lock-screen-symbolic", Gtk.IconSize.MENU)
        doc.label = Gtk.Label()
        doc.label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_can_focus(False)
        close.set_tooltip_text("Close this database (Ctrl+W)")
        close.connect("clicked", lambda *_: self._close_tab(doc))
        head.pack_start(doc.icon, False, False, 0)
        head.pack_start(doc.label, False, False, 0)
        head.pack_start(close, False, False, 0)
        head.show_all()
        page.show()
        doc.page = page
        self._docs[page] = doc
        n = self.tabs.append_page(page, head)
        self.tabs.set_tab_reorderable(page, True)
        self._update_tab(doc)
        self._update_tab_bar()
        return n

    def docs(self):
        """Open tabs, in the order shown."""
        return [self._docs[self.tabs.get_nth_page(i)] for i in range(self.tabs.get_n_pages())]

    def _update_tab_bar(self):
        self.tabs.set_visible(self.tabs.get_n_pages() > 1)

    def _update_tab(self, doc):
        if doc.label is None:
            return
        if doc.db is not None:
            name = doc.db.name or os.path.splitext(os.path.basename(doc.db.path or "New Database"))[0]
            text = name + ("*" if doc.db.modified else "")
        elif doc.path:
            text = os.path.splitext(os.path.basename(doc.path))[0]
        else:
            text = "Start"
        doc.label.set_text(text)
        doc.label.set_width_chars(min(len(text), 30))  # room for the full name (long ones get "…" in the middle)
        doc.icon.set_visible(doc.db is None and bool(doc.path))
        tip = (doc.path or "").replace(os.path.expanduser("~"), "~")
        if doc.db is None and doc.path:
            tip += "\nLocked"
        doc.label.get_parent().set_tooltip_text(tip or None)

    def _remember_view(self):
        self._remember_position()  # also for the next start
        d = self.doc
        d.group_uuid = self.current_group.uuid if self.current_group is not None else None
        d.filter = self.filter_mode
        d.search = self.search.get_text()

    def _on_switch_tab(self, nb, page, num):
        doc = self._docs.get(page)
        if doc is None or doc is self.doc:
            return
        if self.doc.page in self._docs:
            self._remember_view()
        self.doc = doc
        self._show_doc()

    def _show_doc(self):
        d = self.doc
        if d.db is None:
            self.show_unlock(d.path)
            return
        group, flt, search = d.group_uuid, d.filter, d.search
        self.current_group = None
        self.filter_mode = None
        self._suspend_group_sel = True
        self.group_store.clear()  # rows of the previous tab's database
        self.entry_store.clear()
        self._suspend_group_sel = False
        self.search.set_text("")
        self.load_db(d.db)
        if group:
            self._select_group_uuid(group)
        if search:
            self.search.set_text(search)
        elif flt and flt[0] == "special":
            self.special(flt[1])

    def _switch_to(self, doc):
        n = self.tabs.page_num(doc.page)
        if n >= 0 and doc is not self.doc:
            self.tabs.set_current_page(n)

    def _new_tab(self):
        doc = _Doc()
        n = self._add_tab(doc)
        self.tabs.set_current_page(n)
        return doc

    def _find_doc(self, path):
        for d in self.docs():
            if path and d.path and (d.path == path or (os.path.exists(d.path) and os.path.exists(path)
                                                        and os.path.samefile(d.path, path))):
                return d
        return None

    def _make_room(self):
        """Use the current tab if it is empty, otherwise open a new one."""
        if self.doc.db is not None or self.doc.path:
            self._new_tab()

    def _close_tab(self, doc):
        self._switch_to(doc)
        self.close_database()

    def next_tab(self):
        n = self.tabs.get_n_pages()
        if n > 1:
            self.tabs.set_current_page((self.tabs.get_current_page() + 1) % n)

    def prev_tab(self):
        n = self.tabs.get_n_pages()
        if n > 1:
            self.tabs.set_current_page((self.tabs.get_current_page() - 1) % n)

    def _any_unlocked(self):
        return any(d.db is not None for d in self.docs())

    def _restore_tabs(self):
        """Reopen the databases that were open last time (locked)."""
        files = []
        if self.config.get("open_last"):
            files = [p for p in self.config.get("open_files", []) if p and os.path.exists(p)]
            last = self.config.get("last_file")
            if last and os.path.exists(last) and last not in files:
                files.append(last)
        if not files:
            self.show_unlock(None)
            return
        self.show_unlock(files[0])
        for p in files[1:]:
            self._new_tab()
            self.show_unlock(p)
        last = self._find_doc(self.config.get("last_file"))
        if last is not None:
            self._switch_to(last)

    def _save_other(self, doc):
        """Save a database that is open in a tab other than the current one."""
        db = doc.db
        if db is None or not db.path or not self.config.get("auto_save"):
            return
        try:
            if db.changed_on_disk():
                return  # really changed on disk: let the user decide when they open the tab
            if self.config.get("backup_on_save") and db.path not in self._backed_up and os.path.exists(db.path):
                shutil.copy2(db.path, db.path + ".bak")
                self._backed_up.add(db.path)
            kdbx.save_without(db, doc.pending)
            doc.dirty = False
        except Exception as e:
            self.set_status("Could not save %s: %s" % (os.path.basename(db.path), e), 8)
        self._update_tab(doc)
