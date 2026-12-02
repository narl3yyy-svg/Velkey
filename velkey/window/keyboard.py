"""Keyboard shortcuts of the main window."""

from gi.repository import Gdk, Gtk

from .. import autotype


class KeyboardMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ============================================================ keyboard
    SHORTCUTS = [
        ("<Control>n", "new_database", None, True), ("<Control>o", "open_database", None, True),
        ("<Control>s", "save", "db", True), ("<Control><Shift>s", "save_as", "db", True),
        ("<Control>w", "close_database", "db", True), ("<Control>l", "toggle_lock", None, True),
        ("<Control>q", "quit_app", None, True), ("<Control>f", "focus_search", "db", True),
        ("<Control>e", "focus_search", "db", True), ("<Control>g", "password_generator", None, True),
        ("<Control>i", "add_entry", "db", False), ("<Control>k", "duplicate_entry", "entry", False),
        ("Delete", "delete_entries", "entry", False), ("<Control>b", "copy_username", "entry", False),
        ("<Control>c", "copy_password", "entry", False), ("<Control>t", "copy_otp", "entry", False),
        ("<Control>u", "open_url", "entry", False), ("<Control><Shift>u", "copy_url", "entry", False),
        ("<Control>v", "autotype_selected", "entry", False), ("<Control>a", "select_all", "db", False),
        ("F2", "edit_group", "group", True), ("F1", "show_shortcuts", None, True),
        ("<Control>z", "undo_delete", "db", False),
        ("<Control>Tab", "next_tab", None, True), ("<Control><Shift>Tab", "prev_tab", None, True),
        ("<Control>Page_Down", "next_tab", None, True), ("<Control>Page_Up", "prev_tab", None, True),
    ]

    def _on_key(self, w, ev):
        focus = self.get_focus()
        in_text = isinstance(focus, (Gtk.Entry, Gtk.TextView))
        mods = ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK |
                           Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK)
        if autotype.IS_MAC and ev.state & (Gdk.ModifierType.META_MASK | Gdk.ModifierType.MOD2_MASK):
            mods |= Gdk.ModifierType.CONTROL_MASK  # ⌘ works like Ctrl
        kv = Gdk.keyval_to_lower(ev.keyval)
        if ev.keyval == Gdk.KEY_ISO_Left_Tab:
            kv = Gdk.KEY_Tab
        for accel, meth, cond, in_text_ok in self.SHORTCUTS:
            k, m = Gtk.accelerator_parse(accel)
            if k == kv and m == mods:
                if in_text and not in_text_ok:
                    return False
                if focus is self.group_view and meth == "delete_entries":
                    meth = "delete_group"
                if cond == "db" and self.db is None:
                    return False
                if cond == "entry" and not self.selected_entries():
                    return False
                if cond == "group" and self.selected_group() is None:
                    return False
                getattr(self, meth)()
                return True
        # type-to-search from the entry list
        if (focus is self.entry_view or focus is self.group_view) and not mods and self.db is not None:
            ch = Gdk.keyval_to_unicode(ev.keyval)
            if ch and chr(ch).isprintable() and not chr(ch).isspace():
                self.search.grab_focus()
                self.search.set_text(chr(ch))
                self.search.set_position(-1)
                return True
        return False
