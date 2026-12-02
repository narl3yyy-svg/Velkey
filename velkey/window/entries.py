"""The entry list: filters, search, selection and its context menu."""
import time

from gi.repository import Gdk, Gtk

from .. import autotype, dialogs, health, kdbx, otp, theme
from .common import C_OBJ, MASK


class EntriesMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ============================================================== entries
    def refresh_entries(self):
        sel = {e.el for e in self.selected_entries()}
        self.entry_store.clear()
        self._otp_cache.clear()
        if self.db is None:
            self._clear_details()
            return
        if self.filter_mode is not None:
            entries = self._filtered_entries()
        else:
            g = self.current_group or self.db.root_group
            entries = g.entries
        hide_pw = self.config.get("hide_passwords")
        hide_user = self.config.get("hide_usernames")
        for e in entries:
            title = e.title
            user = MASK if (hide_user and e.username) else autotype.resolve_refs(self.db, e.username)
            pw = e.password
            pwd = (MASK if pw else "") if hide_pw else autotype.resolve_refs(self.db, pw)
            notes = e.notes.strip().split("\n", 1)[0] if e.notes else ""
            p = e.parent
            self.entry_store.append([e, title, user, pwd, e.url, notes, theme.node_icon(e),
                                     e.fg_color or None, e.bg_color or None, e.is_expired,
                                     dialogs.fmt_dt(e.modified), p.name if p else ""])
        # restore selection
        if sel:
            for row in self.entry_store:
                if row[C_OBJ].el in sel:
                    self.entry_view.get_selection().select_iter(row.iter)
        self._on_entry_sel(None)

    def _filtered_entries(self):
        mode = self.filter_mode
        db = self.db
        if mode[0] == "search":
            terms = mode[1]
            out = []
            for e in db.all_entries():
                g = e.parent
                if g is not None and not g.effective("searching_enabled"):
                    continue
                if e.matches(terms):
                    out.append(e)
            return out
        name = mode[1]
        allent = db.all_entries()
        now = kdbx.now_utc()
        if name == "all":
            return allent
        if name == "expired":
            return [e for e in allent if e.is_expired]
        if name == "soon":
            import datetime
            lim = now + datetime.timedelta(days=7)
            return [e for e in allent if e.expires and e.expiry_time and e.expiry_time <= lim]
        if name == "otp":
            return [e for e in allent if otp.has_otp(e)]
        if name == "dupes":
            seen = {}
            for e in allent:
                if e.password:
                    seen.setdefault(e.password, []).append(e)
            return [e for lst in seen.values() if len(lst) > 1 for e in lst]
        if name == "weak":
            return [e for e in allent if e.password and health.estimate_bits(e.password) < health.WEAK_BITS]
        if name == "old":
            months = self.config.get("health_max_age_months", health.DEFAULT_MAX_AGE_MONTHS) or \
                health.DEFAULT_MAX_AGE_MONTHS
            return [f.entry for f in health.check(db, months) if f.kind == health.OLD]
        if name == "recent":
            return sorted(allent, key=lambda e: e.modified or now, reverse=True)[:50]
        return allent

    def health_report(self):
        if self.db is None:
            return
        d = dialogs.HealthDialog(self, self.db, self.config, self._show_entry_from_report,
                                 lambda: self.changed(refresh=False))
        d.run()
        d.destroy()

    def _show_entry_from_report(self, e):
        g = e.parent
        if g is not None:
            self._select_group_uuid(g.uuid)
        self._select_entry_el(e.el)

    def special(self, name):
        if self.db is None:
            return
        labels = {"all": "All entries", "expired": "Expired entries", "soon": "Expiring within 7 days",
                  "otp": "Entries with OTP", "dupes": "Entries sharing a password",
                  "weak": "Weak passwords (< %d bits)" % health.WEAK_BITS, "recent": "Recently modified",
                  "old": "Passwords not changed in %d months" % (
                      self.config.get("health_max_age_months", health.DEFAULT_MAX_AGE_MONTHS)
                      or health.DEFAULT_MAX_AGE_MONTHS)}
        self.filter_mode = ("special", name, labels.get(name, name))
        self._suspend_group_sel = True
        self.group_view.get_selection().unselect_all()
        self._suspend_group_sel = False
        self._apply_column_visibility()
        self.refresh_entries()

    def _on_search(self, entry):
        if self.db is None:
            return
        text = entry.get_text().strip().lower()
        if text:
            self.filter_mode = ("search", text.split(), "Search: %s" % entry.get_text().strip())
            self._suspend_group_sel = True
            self.group_view.get_selection().unselect_all()
            self._suspend_group_sel = False
            self._apply_column_visibility()
            self.refresh_entries()
            if len(self.entry_store):
                self.entry_view.get_selection().select_path(Gtk.TreePath.new_first())
        else:
            self.filter_mode = None
            self._apply_column_visibility()
            if self.current_group is not None and self._select_group_uuid(self.current_group.uuid):
                pass
            else:
                self._select_group_uuid(self.db.root_group.uuid)
            self.refresh_entries()

    def _search_key(self, w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            w.set_text("")
            self.entry_view.grab_focus()
            return True
        if ev.keyval == Gdk.KEY_Down:
            self._focus_list()
            return True
        return False

    def _focus_list(self):
        if len(self.entry_store):
            if not self.selected_entries():
                self.entry_view.get_selection().select_path(Gtk.TreePath.new_first())
            self.entry_view.grab_focus()

    def focus_search(self):
        self.search.grab_focus()
        self.search.select_region(0, -1)

    def selected_entries(self):
        m, paths = self.entry_view.get_selection().get_selected_rows()
        return [m[p][C_OBJ] for p in paths]

    def selected_entry(self):
        s = self.selected_entries()
        return s[0] if s else None

    def select_all(self):
        self.entry_view.get_selection().select_all()

    def _on_entry_sel(self, sel):
        self.update_actions()
        self._default_status()
        self._show_details(self.selected_entry())
        self._remember_position()

    def _otp_cell(self, col, cell, model, it, data):
        e = model[it][C_OBJ]
        key = id(e.el)
        if key not in self._otp_cache:
            self._otp_cache[key] = otp.from_entry(e)
        cfg = self._otp_cache[key]
        if cfg is None:
            cell.set_property("text", "")
        else:
            try:
                c = cfg.code()
                if len(c) == 6:
                    c = c[:3] + " " + c[3:]
                cell.set_property("text", "%s  %2ds" % (c, cfg.remaining()))
            except Exception:
                cell.set_property("text", "error")

    def _tick(self):
        if self.db is not None and self.stack.get_visible_child_name() == "db":
            if self.columns["otp"][0].get_visible() and any(v for v in self._otp_cache.values()):
                self.entry_view.queue_draw()
            if self._details_otp:
                lbl, bar, cfg = self._details_otp
                c = cfg.code()
                rem = cfg.remaining()
                lbl.set_text(c[:3] + " " + c[3:] if len(c) == 6 else c)
                bar.set_fraction(rem / cfg.period)
                bar.set_tooltip_text("%d s remaining" % rem)
        if self._clip_timer and self._clip_deadline:
            left = int(self._clip_deadline - time.time() + 0.99)
            if left > 0:
                self.status_right.set_text("Clipboard clears in %ds" % left)
        return True

    def _entry_button(self, view, ev):
        if self.db is None:
            return False
        r = view.get_path_at_pos(int(ev.x), int(ev.y))
        if ev.button == 3:
            if r and not view.get_selection().path_is_selected(r[0]):
                view.get_selection().unselect_all()
                view.get_selection().select_path(r[0])
            self._entry_menu(ev)
            return True
        return False

    def _entry_activated(self, view, path, col):
        """Double-click: URL opens in the default browser, user name / password /
        OTP are copied, anything else edits. Enter always edits."""
        ev = Gtk.get_current_event()
        if ev is not None and ev.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType._2BUTTON_PRESS):
            key = next((k for k, (c, _r) in self.columns.items() if c is col), None)
            actions = {"user": self.copy_username, "pass": self.copy_password, "url": self.open_url,
                       "otp": self.copy_otp}
            if key in actions:
                actions[key]()
                return
        self.edit_entry()

    def _entry_menu(self, ev):
        n = len(self.selected_entries())
        has = bool(n)
        groups = []

        def walk(g, depth):
            groups.append((g, depth))
            for c in g.groups:
                walk(c, depth + 1)
        walk(self.db.root_group, 0)
        move = [("    " * d + g.name.replace("_", "__"), (lambda g=g: self.move_selected(g))) for g, d in groups]
        items = [
            ("Copy _User Name", self.copy_username, "<Control>b", "entry"),
            ("Copy _Password", self.copy_password, "<Control>c", "entry"),
            ("Copy _TOTP", self.copy_otp, "<Control>t", "entry"),
            ("Copy U_RL", self.copy_url, "<Control><Shift>u", "entry"),
            ("_Open URL", self.open_url, "<Control>u", "entry"),
            ("Perform Auto-T_ype", self.autotype_selected, "<Control>v", "entry"),
            None,
            ("_Add Entry…", self.add_entry, "<Control>i"),
            ("_Edit Entry…", self.edit_entry, "Return", "entry"),
            ("D_uplicate Entry", self.duplicate_entry, "<Control>k", "entry"),
            ("_Move to Group", move),
            ("Copy to Data_base", [(self._doc_name(d).replace("_", "__"), (lambda d=d: self.copy_to_database(d)))
                                   for d in self.docs() if d is not self.doc and d.db is not None]
             or [("(unlock another database in a tab first)", None)]),
            ("E_xport Selected Entry…" if n <= 1 else "E_xport %d Selected Entries…" % n,
             self.export_entries, None, "entry"),
            ("_Import Entries…", self.import_entries),
            None,
            ("_Delete Entry" if n <= 1 else "_Delete %d Entries" % n, self.delete_entries, "Delete", "entry"),
        ]
        m = Gtk.Menu()
        self._fill_menu(m, items)
        before = len(self.action_widgets)
        for mi in m.get_children():
            if not has and isinstance(mi, Gtk.MenuItem) and mi.get_label() not in ("_Add Entry…", "_Import Entries…"):
                if not isinstance(mi, Gtk.SeparatorMenuItem):
                    mi.set_sensitive(False)
        # do not keep transient menu items in the action list
        self.action_widgets = [a for a in self.action_widgets if a[0].get_parent() is not m]
        del before
        m.attach_to_widget(self.entry_view, None)
        m.show_all()
        m.popup_at_pointer(ev)

    def move_selected(self, group):
        moved = False
        for e in self.selected_entries():
            if e.parent is None or e.parent.el is not group.el:
                e.move_to(group)
                moved = True
        if moved:
            self.changed()

    # ------------------------------------------------------------- details
