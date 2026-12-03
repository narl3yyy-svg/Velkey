"""Building the window: menus, toolbar, status bar, unlock and database pages;
enabling actions and the title / status line."""
import os
import sys

from gi.repository import GLib, Gdk, GdkPixbuf, Gtk, Pango

from .. import dialogs
from .common import APP_NAME, C_BG, C_FG, C_GROUP, C_ICON, C_MOD, C_NOTES, C_PASS, C_STRIKE, C_TITLE, C_URL, C_USER, TARGET_ENTRY, TARGET_GROUP


class UiMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ================================================================ build
    def _menu(self, bar, title, items):
        top = Gtk.MenuItem.new_with_mnemonic(title)
        menu = Gtk.Menu()
        top.set_submenu(menu)
        self._fill_menu(menu, items)
        bar.append(top)
        return menu

    @staticmethod
    def _popup_once(menu, widget):
        """Attach a context menu built for one use to `widget`. It is destroyed
        after it closes (later, so the chosen item still runs), and at the
        latest when the next one is built. Attached menus otherwise live as
        long as the view, with every handler and the entries they captured."""
        for old in Gtk.Menu.get_for_attach_widget(widget):
            if getattr(old, "_velkey_once", False):
                old.destroy()
        menu._velkey_once = True
        menu.attach_to_widget(widget, None)
        menu.connect("deactivate", lambda m: GLib.idle_add(m.destroy))
        return menu

    def _fill_menu(self, menu, items):
        for it in items:
            if it is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            label, cb, accel, cond = (list(it) + [None, None])[:4]
            if isinstance(cb, list):
                mi = Gtk.MenuItem.new_with_mnemonic(label)
                sub = Gtk.Menu()
                self._fill_menu(sub, cb)
                mi.set_submenu(sub)
            elif isinstance(cb, tuple) and cb[0] == "check":
                mi = Gtk.CheckMenuItem.new_with_mnemonic(label)
                mi.set_active(bool(self.config.get(cb[1])))
                mi.connect("toggled", lambda m, k=cb[1], f=cb[2]: f(k, m.get_active()))
            else:
                mi = Gtk.MenuItem.new_with_mnemonic(label)
                if cb:
                    mi.connect("activate", lambda _m, f=cb: f())
            if accel:
                key, mods = Gtk.accelerator_parse(accel)
                child = mi.get_child()
                if isinstance(child, Gtk.AccelLabel):
                    child.set_accel(key, mods)
            if cond:
                self.action_widgets.append((mi, cond))
            menu.append(mi)

    def _build_menubar(self):
        bar = Gtk.MenuBar()
        self.recent_menu = Gtk.Menu()
        self._menu(bar, "_File", [
            ("_New…", self.new_database, "<Control>n"),
            ("_Open…", self.open_database, "<Control>o"),
            ("Open _Recent", None),
            ("_Close", self.close_database, "<Control>w", "db"),
            None,
            ("_Save", self.save, "<Control>s", "db"),
            ("Save _As…", self.save_as, "<Control><Shift>s", "db"),
            None,
            ("_Import Entries from KeePass File…", self.import_entries, None, "db"),
            ("_Merge From Database…", self.merge_from_database, None, "db"),
            ("Export Selected _Entries…", self.export_entries, None, "entry"),
            ("_Export to CSV…", self.export_csv, None, "db"),
            None,
            ("Database _Settings…", self.database_settings, None, "db"),
            ("Change _Master Key…", self.change_master_key, None, "db"),
        ] + ([("Set Up _Touch ID for This Database…", self.setup_touchid, None, "db"),
              ("Forget Touch ID for This Database", self.forget_touchid, None, "db")]
             if sys.platform == "darwin" else []) + [
            None,
            ("_Lock Workspace", self.toggle_lock, "<Control>l"),
            ("E_xit", self.quit_app, "<Control>q"),
        ])
        file_menu = bar.get_children()[0].get_submenu()
        file_menu.get_children()[2].set_submenu(self.recent_menu)
        self._menu(bar, "_Group", [
            ("_Add Group…", self.add_group, None, "db"),
            ("_Edit Group…", self.edit_group, "F2", "group"),
            ("_Delete Group", self.delete_group, None, "group"),
            None,
            ("Empty _Recycle Bin", self.empty_recycle_bin, None, "db"),
        ])
        self._menu(bar, "_Entry", [
            ("_Add Entry…", self.add_entry, "<Control>i", "db"),
            ("_Edit Entry…", self.edit_entry, "Return", "entry"),
            ("D_uplicate Entry", self.duplicate_entry, "<Control>k", "entry"),
            ("_Delete Entry", self.delete_entries, "Delete", "entry"),
            ("_Undo Delete", self.undo_delete, "<Control>z", "db"),
            None,
            ("Copy to Other Data_base…", self.copy_to_other_database, None, "entry"),
            ("E_xport Selected Entries…", self.export_entries, None, "entry"),
            ("_Import Entries…", self.import_entries, None, "db"),
            None,
            ("Copy _User Name", self.copy_username, "<Control>b", "entry"),
            ("Copy _Password", self.copy_password, "<Control>c", "entry"),
            ("Copy _TOTP", self.copy_otp, "<Control>t", "entry"),
            ("Copy U_RL", self.copy_url, "<Control><Shift>u", "entry"),
            ("_Open URL", self.open_url, "<Control>u", "entry"),
            None,
            ("Perform Auto-_Type", self.autotype_selected, "<Control>v", "entry"),
            None,
            ("Select _All", self.select_all, "<Control>a", "db"),
        ])
        self._menu(bar, "F_ind", [
            ("_Find…", self.focus_search, "<Control>f", "db"),
            None,
            ("Show _All Entries", lambda: self.special("all"), None, "db"),
            ("_Expired Entries", lambda: self.special("expired"), None, "db"),
            ("Entries Expiring in _7 Days", lambda: self.special("soon"), None, "db"),
            ("Entries with _OTP", lambda: self.special("otp"), None, "db"),
            ("_Duplicate Passwords", lambda: self.special("dupes"), None, "db"),
            ("_Weak Passwords", lambda: self.special("weak"), None, "db"),
            ("_Old Passwords", lambda: self.special("old"), None, "db"),
            ("Recently _Modified", lambda: self.special("recent"), None, "db"),
        ])
        self._menu(bar, "_View", [
            ("Show _Toolbar", ("check", "show_toolbar", self._toggle_view)),
            ("Show Entry _Details", ("check", "show_details", self._toggle_view)),
            None,
            ("_Columns", [
                ("User Name", ("check", "col_user", self._toggle_col)),
                ("Password", ("check", "col_pass", self._toggle_col)),
                ("URL", ("check", "col_url", self._toggle_col)),
                ("Notes", ("check", "col_notes", self._toggle_col)),
                ("OTP", ("check", "show_otp_column", self._toggle_col)),
                ("Last Modified", ("check", "col_mod", self._toggle_col)),
            ]),
            ("_Hide Passwords", ("check", "hide_passwords", self._toggle_view)),
            ("Hide User _Names", ("check", "hide_usernames", self._toggle_view)),
        ])
        self._menu(bar, "_Tools", [
            ("_Password Generator…", self.password_generator, "<Control>g"),
            ("Password _Health Report…", self.health_report, None, "db"),
            None,
            ("_Options…", self.options, None),
        ])
        self._menu(bar, "_Help", [
            ("_Keyboard Shortcuts", self.show_shortcuts, "F1"),
            ("_About Velkey", self.about),
        ])
        return bar

    def _tb_button(self, box, icon, tip, cb, cond=None):
        b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        b.set_tooltip_text(tip)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.connect("clicked", lambda *_: cb())
        b.set_can_focus(False)
        box.pack_start(b, False, False, 0)
        if cond:
            self.action_widgets.append((b, cond))
        return b

    def _tb_sep(self, box):
        s = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        s.get_style_context().add_class("tb-sep")
        box.pack_start(s, False, False, 0)

    def _build_toolbar(self):
        box = Gtk.Box(spacing=2)
        box.get_style_context().add_class("pk-toolbar")
        self._tb_button(box, "document-new-symbolic", "New database (Ctrl+N)", self.new_database)
        self._tb_button(box, "document-open-symbolic", "Open database (Ctrl+O)", self.open_database)
        self._tb_button(box, "document-save-symbolic", "Save (Ctrl+S)", self.save, "db")
        self._tb_sep(box)
        self._tb_button(box, "list-add-symbolic", "Add entry (Ctrl+I)", self.add_entry, "db")
        self._tb_button(box, "document-edit-symbolic", "Edit entry (Enter)", self.edit_entry, "entry")
        self._tb_button(box, "edit-delete-symbolic", "Delete entry (Del)", self.delete_entries, "entry")
        self._tb_sep(box)
        self._tb_button(box, "avatar-default-symbolic", "Copy user name (Ctrl+B)", self.copy_username, "entry")
        self._tb_button(box, "dialog-password-symbolic", "Copy password (Ctrl+C)", self.copy_password, "entry")
        self._tb_button(box, "velkey-totp-symbolic", "Copy TOTP (Ctrl+T)", self.copy_otp, "entry")
        self._tb_button(box, "velkey-autotype-symbolic", "Perform Auto-Type (Ctrl+V)", self.autotype_selected, "entry")
        self._tb_sep(box)
        self._tb_button(box, "system-lock-screen-symbolic", "Lock workspace (Ctrl+L)", self.toggle_lock)
        spacer = Gtk.Box()
        box.pack_start(spacer, True, True, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search  (Ctrl+F)")
        self.search.get_style_context().add_class("search")
        self.search.connect("search-changed", self._on_search)
        self.search.connect("activate", lambda *_: self._focus_list())
        self.search.connect("key-press-event", self._search_key)
        self.action_widgets.append((self.search, "db"))
        box.pack_end(self.search, False, False, 4)
        return box

    def _build_statusbar(self):
        box = Gtk.Box(spacing=12)
        box.get_style_context().add_class("statusbar")
        self.status = Gtk.Label(xalign=0)
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        self.status_right = Gtk.Label(xalign=1)
        box.pack_start(self.status, True, True, 0)
        box.pack_end(self.status_right, False, False, 0)
        return box

    # ------------------------------------------------------------- unlock UI
    def _build_unlock_page(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.get_style_context().add_class("welcome-bg")
        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        center.set_halign(Gtk.Align.CENTER)
        center.set_valign(Gtk.Align.CENTER)
        center.set_size_request(440, -1)
        logo = Gtk.Image.new_from_icon_name("velkey", Gtk.IconSize.DIALOG)
        logo.set_pixel_size(84)
        center.pack_start(logo, False, False, 0)
        t = Gtk.Label(label=APP_NAME)
        t.get_style_context().add_class("title-big")
        center.pack_start(t, False, False, 0)
        self.unlock_file = Gtk.Label()
        self.unlock_file.get_style_context().add_class("dim")
        self.unlock_file.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.unlock_file.set_max_width_chars(50)
        center.pack_start(self.unlock_file, False, False, 0)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        card.get_style_context().add_class("unlock-card")
        self.unlock_pw = dialogs.password_entry(placeholder="Master password")
        self.unlock_pw.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "dialog-password-symbolic")
        self.unlock_pw.connect("activate", lambda *_: self.do_unlock())
        card.pack_start(self.unlock_pw, False, False, 0)
        krow = Gtk.Box(spacing=6)
        self.unlock_kf = Gtk.Entry()
        self.unlock_kf.set_placeholder_text("Key file (optional)")
        self.unlock_kf.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "document-properties-symbolic")
        self.unlock_kf.connect("activate", lambda *_: self.do_unlock())
        kb = Gtk.Button.new_from_icon_name("document-open-symbolic", Gtk.IconSize.BUTTON)
        kb.set_tooltip_text("Browse for key file")
        kb.connect("clicked", self._browse_keyfile)
        krow.pack_start(self.unlock_kf, True, True, 0)
        krow.pack_start(kb, False, False, 0)
        card.pack_start(krow, False, False, 0)
        self.unlock_hw_row = Gtk.Box(spacing=6)
        self.unlock_hw_row.pack_start(Gtk.Label(label="Hardware key"), False, False, 0)
        self.unlock_hw = dialogs.hwkey_combo()
        self.unlock_hw_row.pack_start(self.unlock_hw, True, True, 0)
        self.unlock_hw_row.set_no_show_all(True)
        self.unlock_hw.show()
        self.unlock_hw_row.get_children()[0].show()
        card.pack_start(self.unlock_hw_row, False, False, 0)
        self.unlock_err = Gtk.Label(xalign=0)
        self.unlock_err.get_style_context().add_class("error")
        self.unlock_err.set_line_wrap(True)
        card.pack_start(self.unlock_err, False, False, 0)
        self.unlock_btn = Gtk.Button()
        ub = Gtk.Box(spacing=8)
        ub.set_halign(Gtk.Align.CENTER)
        self.unlock_spinner = Gtk.Spinner()
        ub.pack_start(self.unlock_spinner, False, False, 0)
        self.unlock_btn_lbl = Gtk.Label(label="Unlock")
        ub.pack_start(self.unlock_btn_lbl, False, False, 0)
        self.unlock_btn.add(ub)
        self.unlock_btn.get_style_context().add_class("suggested-action")
        self.unlock_btn.connect("clicked", lambda *_: self.do_unlock())
        card.pack_start(self.unlock_btn, False, False, 4)
        # macOS: Touch ID (shown only for databases where it was set up)
        self.touch_btn = Gtk.Button(label="Unlock with Touch ID")
        self.touch_btn.set_no_show_all(True)
        self.touch_btn.connect("clicked", lambda *_: self._touchid_unlock())
        card.pack_start(self.touch_btn, False, False, 0)
        self._touch_tried = None      # path the fingerprint prompt already came up for
        self._unlock_via_touch = False
        self._typed_pw = None
        self.unlock_card = card
        center.pack_start(card, False, False, 6)

        links = Gtk.Box(spacing=8)
        links.set_halign(Gtk.Align.CENTER)
        b1 = Gtk.Button(label="Open Database…")
        b1.connect("clicked", lambda *_: self.open_database())
        b2 = Gtk.Button(label="Create New Database…")
        b2.connect("clicked", lambda *_: self.new_database())
        links.pack_start(b1, False, False, 0)
        links.pack_start(b2, False, False, 0)
        center.pack_start(links, False, False, 0)
        self.recent_lbl = Gtk.Label(label="RECENT", xalign=0)
        self.recent_lbl.get_style_context().add_class("section")
        center.pack_start(self.recent_lbl, False, False, 8)
        self.recent_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        center.pack_start(self.recent_box, False, False, 0)
        sw = Gtk.ScrolledWindow()
        sw.get_style_context().add_class("plain")
        sw.add(center)
        outer.pack_start(sw, True, True, 0)
        return outer

    def _browse_keyfile(self, *_):
        fc = Gtk.FileChooserDialog(title="Select Key File", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK)
        if fc.run() == Gtk.ResponseType.OK:
            self.unlock_kf.set_text(fc.get_filename())
        fc.destroy()
        self.unlock_pw.grab_focus()

    def _refresh_recent(self):
        for c in self.recent_box.get_children():
            c.destroy()
        for c in self.recent_menu.get_children():
            c.destroy()
        rec = [p for p in self.config.get("recent_files") if os.path.exists(p)]
        self.recent_lbl.set_visible(bool(rec))
        for p in rec:
            b = Gtk.Button()
            b.get_style_context().add_class("recent")
            hb = Gtk.Box(spacing=10)
            img = Gtk.Image.new_from_icon_name("dialog-password-symbolic", Gtk.IconSize.BUTTON)
            hb.pack_start(img, False, False, 0)
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            n = Gtk.Label(label=os.path.basename(p), xalign=0)
            d = Gtk.Label(label=os.path.dirname(p).replace(os.path.expanduser("~"), "~"), xalign=0)
            d.get_style_context().add_class("dim")
            d.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            vb.pack_start(n, False, False, 0)
            vb.pack_start(d, False, False, 0)
            hb.pack_start(vb, True, True, 0)
            b.add(hb)
            b.connect("clicked", lambda _b, path=p: self.open_path(path))
            self.recent_box.pack_start(b, False, False, 0)
            mi = Gtk.MenuItem(label=p.replace(os.path.expanduser("~"), "~"))
            mi.connect("activate", lambda _m, path=p: self.open_path(path))
            self.recent_menu.append(mi)
        if not rec:
            mi = Gtk.MenuItem(label="(empty)")
            mi.set_sensitive(False)
            self.recent_menu.append(mi)
        self.recent_menu.show_all()
        self.recent_box.show_all()

    # ------------------------------------------------------------- db page
    def _build_db_page(self):
        self.hpaned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.hpaned.set_position(self.config.get("pane_groups"))
        # groups
        self.group_store = Gtk.TreeStore(object, str, GdkPixbuf.Pixbuf, int)
        self.group_view = Gtk.TreeView(model=self.group_store)
        self.group_view.set_headers_visible(False)
        self.group_view.get_style_context().add_class("groups")
        self.group_view.set_enable_search(False)
        col = Gtk.TreeViewColumn()
        pr = Gtk.CellRendererPixbuf()
        pr.set_padding(4, 3)
        col.pack_start(pr, False)
        col.add_attribute(pr, "pixbuf", 2)
        tr = Gtk.CellRendererText()
        tr.set_property("ellipsize", Pango.EllipsizeMode.END)
        col.pack_start(tr, True)
        col.add_attribute(tr, "text", 1)
        col.add_attribute(tr, "weight", 3)
        self.group_view.append_column(col)
        self.group_view.get_selection().connect("changed", self._on_group_sel)
        self.group_view.connect("row-expanded", lambda v, it, p: self._set_expanded(it, True))
        self.group_view.connect("row-collapsed", lambda v, it, p: self._set_expanded(it, False))
        self.group_view.connect("button-press-event", self._group_button)
        self.group_view.connect("row-activated", lambda *_: self.edit_group())
        tgt_e = Gtk.TargetEntry.new(TARGET_ENTRY, Gtk.TargetFlags.SAME_APP, 1)
        tgt_g = Gtk.TargetEntry.new(TARGET_GROUP, Gtk.TargetFlags.SAME_APP, 2)
        self.group_view.enable_model_drag_source(Gdk.ModifierType.BUTTON1_MASK, [tgt_g], Gdk.DragAction.MOVE)
        self.group_view.enable_model_drag_dest([tgt_e, tgt_g], Gdk.DragAction.MOVE)
        self.group_view.connect("drag-data-get", self._group_drag_get)
        self.group_view.connect("drag-data-received", self._group_drag_received)
        gsw = Gtk.ScrolledWindow()
        gsw.add(self.group_view)
        self.hpaned.pack1(gsw, False, False)

        # entries
        self.vpaned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        self.entry_store = Gtk.ListStore(object, str, str, str, str, str, GdkPixbuf.Pixbuf, str, str, bool, str, str)
        for c in (C_TITLE, C_USER, C_URL, C_NOTES, C_GROUP, C_MOD):
            self.entry_store.set_sort_func(c, self._sort_str, c)
        self.entry_view = Gtk.TreeView(model=self.entry_store)
        self.entry_view.set_enable_search(False)
        self.entry_view.set_rubber_banding(True)
        self.entry_view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self.entry_view.get_selection().connect("changed", self._on_entry_sel)
        self.entry_view.connect("button-press-event", self._entry_button)
        self.entry_view.connect("row-activated", self._entry_activated)
        self.entry_view.enable_model_drag_source(Gdk.ModifierType.BUTTON1_MASK, [tgt_e], Gdk.DragAction.MOVE)
        self.entry_view.connect("drag-data-get", self._entry_drag_get)
        self.columns = {}
        widths = self.config.get("column_widths")

        def add_col(key, title, cid, width, icon=False):
            c = Gtk.TreeViewColumn(title)
            if icon:
                pr = Gtk.CellRendererPixbuf()
                pr.set_padding(4, 0)
                c.pack_start(pr, False)
                c.add_attribute(pr, "pixbuf", C_ICON)
            r = Gtk.CellRendererText()
            r.set_property("ellipsize", Pango.EllipsizeMode.END)
            r.set_padding(4, 5)
            c.pack_start(r, True)
            if cid is not None:
                c.add_attribute(r, "text", cid)
                c.add_attribute(r, "strikethrough", C_STRIKE)
                c.add_attribute(r, "foreground", C_FG)
                c.add_attribute(r, "cell-background", C_BG)
                c.set_sort_column_id(cid)
            c.set_resizable(True)
            c.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            c.set_fixed_width(widths.get(key, width))
            c.set_reorderable(True)
            c.set_min_width(40)
            self.entry_view.append_column(c)
            self.columns[key] = (c, r)
            return c, r
        add_col("title", "Title", C_TITLE, 220, icon=True)
        add_col("user", "User Name", C_USER, 170)
        add_col("pass", "Password", C_PASS, 110)
        add_col("url", "URL", C_URL, 210)
        add_col("notes", "Notes", C_NOTES, 180)
        oc, orr = add_col("otp", "OTP", None, 110)
        oc.set_cell_data_func(orr, self._otp_cell)
        orr.set_property("family", "monospace")
        add_col("mod", "Last Modified", C_MOD, 150)
        add_col("group", "Group", C_GROUP, 140)
        esw = Gtk.ScrolledWindow()
        esw.add(self.entry_view)
        self.vpaned.pack1(esw, True, False)

        # details
        self.details_box = Gtk.ScrolledWindow()
        self.details_box.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.details.get_style_context().add_class("details")
        self.details_box.add(self.details)
        self.details_box.set_size_request(-1, 120)
        self.vpaned.pack2(self.details_box, False, True)
        self.hpaned.pack2(self.vpaned, True, False)
        GLib.idle_add(self._restore_vpaned)
        return self.hpaned

    def _restore_vpaned(self):
        h = self.vpaned.get_allocated_height()
        if h > 200:
            self.vpaned.set_position(max(150, h - int(self.config.get("pane_details") * 0.5)))
        else:
            GLib.timeout_add(100, self._restore_vpaned)
        return False

    @staticmethod
    def _sort_str(model, a, b, col):
        x = (model.get_value(a, col) or "").casefold()
        y = (model.get_value(b, col) or "").casefold()
        return (x > y) - (x < y)

    def _apply_column_visibility(self):
        vis = {"user": "col_user", "pass": "col_pass", "url": "col_url", "notes": "col_notes",
               "otp": "show_otp_column", "mod": "col_mod"}
        for key, cfg in vis.items():
            default = key not in ("mod",)
            v = self.config.get(cfg, default)
            self.columns[key][0].set_visible(bool(v))
        self.columns["group"][0].set_visible(self.filter_mode is not None)

    def _toggle_col(self, key, value):
        self.config.set(key, value)
        self._apply_column_visibility()

    def _toggle_view(self, key, value):
        self.config.set(key, value)
        if key == "show_toolbar":
            self.toolbar.set_visible(value)
        elif key == "show_details":
            self.details_box.set_visible(value)
        else:
            self.refresh_entries()

    # ============================================================ state mgmt
    def update_actions(self):
        has_db = self.db is not None
        sel = self.selected_entries()
        g = self.selected_group()
        for w, cond in self.action_widgets:
            if cond == "db":
                w.set_sensitive(has_db)
            elif cond == "entry":
                w.set_sensitive(has_db and bool(sel))
            elif cond == "group":
                w.set_sensitive(has_db and g is not None)
        self.update_title()

    def update_title(self):
        self._update_tab(self.doc)
        if self.db is None:
            self.set_title(("Locked — " if self.db_path else "") + APP_NAME)
            return
        name = self.db.name or os.path.splitext(os.path.basename(self.db.path or "New Database"))[0]
        self.set_title("%s%s — %s" % (name, "*" if self.db.modified else "", APP_NAME))
        if self.app.tray and self.app.tray.ok:
            self.app.tray.set_tooltip("%s — %s" % (APP_NAME, name))

    def set_status(self, text, seconds=0):
        self.status.set_text(text)
        if self._status_timer:
            GLib.source_remove(self._status_timer)
            self._status_timer = None
        if seconds:
            def back():
                self._status_timer = None
                self._default_status()
                return False
            self._status_timer = GLib.timeout_add_seconds(seconds, back)

    def _default_status(self):
        if self.db is None:
            self.status.set_text("Locked" if self.db_path else "Ready")
            return
        n = len(self.entry_store)
        s = len(self.selected_entries())
        what = ""
        if self.filter_mode:
            what = "  ·  %s" % (self.filter_mode[2] if len(self.filter_mode) > 2 else "Search results")
        self.status.set_text("%d of %d selected%s" % (s, n, what))

    def changed(self, refresh=True, deletion=False):
        if self.db is None:
            return
        self.db.modified = True
        if not deletion:
            self.doc.dirty = True
        if refresh:
            self.refresh_all()
        self.update_title()
        if self.config.get("auto_save") and self.db.path:
            GLib.idle_add(lambda: (self.save(quiet=True), False)[1])
