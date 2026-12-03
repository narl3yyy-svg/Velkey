"""Unlocking, opening, creating and closing databases (and Touch ID)."""
import os
import threading

from gi.repository import GLib, Gtk

from .. import dialogs, hwkey, kdbx, memory, theme, touchid
from .common import C_OBJ


class UnlockMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ============================================================ unlock / open
    def show_unlock(self, path=None):
        self.db = None
        if path and not os.path.exists(path):
            path = None
        self.db_path = path
        self.entry_store.clear()
        self.group_store.clear()
        self._otp_cache.clear()
        self.current_group = None
        self.filter_mode = None
        self.search.set_text("")
        self._clear_details()
        self._refresh_recent()
        self.unlock_err.set_text("")
        self.unlock_pw.set_text("")
        self.unlock_card.set_visible(path is not None)
        if path:
            self.unlock_file.set_text(path.replace(os.path.expanduser("~"), "~"))
            kf = self.config.get("last_keyfiles").get(path, "")
            self.unlock_kf.set_text(kf)
            slot = self.config.get("hwkey_slots", {}).get(path, 0)
            self.unlock_hw.set_active_id(str(slot))
            self.unlock_hw_row.set_visible(bool(slot) or hwkey.available())
        else:
            self.unlock_file.set_text("Open a KeePass database (.kdbx) to get started")
        self.stack.set_visible_child_name("unlock")
        self.update_actions()
        self._default_status()
        if path:
            GLib.idle_add(lambda: (self.unlock_pw.grab_focus(), False)[1])
        self._touch_tried = None
        self.touch_btn.set_visible(self._touchid_enabled(path))
        GLib.timeout_add(350, lambda: (self._touchid_auto(), False)[1])

    # ------------------------------------------------------------ Touch ID
    def _touchid_enabled(self, path):
        return bool(path) and touchid.available() and bool(self.config.get("touchid", {}).get(path))

    def _touchid_disable(self, path):
        touchid.forget(path)
        self.config.data.setdefault("touchid", {}).pop(path, None)
        self.touch_btn.hide()
        self.config.save()

    def _touchid_auto(self):
        """Bring up the fingerprint prompt once per unlock screen, when Velkey is in front."""
        path = self.db_path
        if (self.db is None and path and self._touch_tried != path and self.is_active()
                and self.stack.get_visible_child_name() == "unlock" and self._touchid_enabled(path)):
            self._touchid_unlock()

    def _touchid_unlock(self):
        path = self.db_path
        if not self._touchid_enabled(path) or not self.unlock_btn.get_sensitive():
            return
        self._touch_tried = path
        self.unlock_err.set_text("")
        self.touch_btn.set_sensitive(False)
        name = os.path.splitext(os.path.basename(path))[0]

        def work():
            status, pw = touchid.unlock(path, "unlock “%s”" % name)
            GLib.idle_add(done, status, pw)

        def done(status, pw):
            self.touch_btn.set_sensitive(True)
            if path != self.db_path or self.db is not None:
                return False  # moved on meanwhile
            if status == "ok":
                self._unlock_via_touch = True
                self.unlock_pw.set_text(pw)
                self.do_unlock()
            elif status == "missing":
                self._touchid_disable(path)
                self.unlock_err.set_text("Touch ID was not set up for this database any more. Type your password.")
            elif status != "cancelled":
                self.unlock_err.set_text("Touch ID is not available right now. Type your password.")
            self.unlock_pw.grab_focus()
            return False
        threading.Thread(target=work, daemon=True).start()

    def _touchid_offer(self, path, password):
        """After unlocking with the typed password: offer Touch ID once per database."""
        if (not touchid.available() or self._touchid_enabled(path)
                or self.config.get("touchid_declined", {}).get(path)):
            return
        name = os.path.splitext(os.path.basename(path))[0]
        if dialogs.confirm(self, "Unlock “%s” with Touch ID next time?" % name,
                           "Velkey keeps your master password in this Mac's Keychain, encrypted by macOS and "
                           "only usable after your fingerprint. You can always type the password instead, and "
                           "turn this off with File → Forget Touch ID for This Database.", "Use Touch ID"):
            if touchid.store(path, password):
                self.config.data.setdefault("touchid", {})[path] = True
                self.set_status("Touch ID is set up for “%s”" % name, 6)
            else:
                dialogs.error(self, "Touch ID could not be set up", "macOS did not accept the Keychain entry.")
        else:
            self.config.data.setdefault("touchid_declined", {})[path] = True
        self.config.save()

    def setup_touchid(self):
        """File → Set Up Touch ID: works any time, or says exactly why it can't."""
        path = self.db_path
        if self.db is None or not path:
            return
        if not touchid.refresh():
            dialogs.message(self, "Touch ID can't be set up", touchid.reason())
            return
        name = os.path.splitext(os.path.basename(path))[0]
        if self._touchid_enabled(path):
            dialogs.message(self, "Touch ID is already set up for “%s”" % name,
                            "The unlock screen asks for your fingerprint. To turn it off, use "
                            "File → Forget Touch ID for This Database.")
            return
        pw = dialogs.ask_master_password(self, "Set Up Touch ID for “%s”" % name,
                                         "Enter the master password once. Velkey keeps it in this Mac's Keychain, "
                                         "encrypted by macOS and only usable after your fingerprint.")
        if pw is None:
            return
        if kdbx.composite_key(pw if (pw or not self.keyfile) else None, self.keyfile) != self.db._composite:
            dialogs.error(self, "That is not this database's master password", "Touch ID was not set up.")
            return
        if not touchid.store(path, pw):
            dialogs.error(self, "Touch ID could not be set up", "macOS did not accept the Keychain entry.")
            return
        self.config.data.setdefault("touchid", {})[path] = True
        self.config.data.setdefault("touchid_declined", {}).pop(path, None)
        self.config.save()
        self.set_status("Touch ID is set up for “%s”: it is used the next time you unlock" % name, 8)

    def forget_touchid(self):
        path = self.db_path
        if not path:
            return
        self._touchid_disable(path)
        self.config.data.setdefault("touchid_declined", {})[path] = True
        self.config.save()
        self.set_status("Touch ID is off for “%s”; its saved password was removed from the Keychain"
                        % os.path.basename(path), 8)

    def _set_unlock_busy(self, busy):
        for w in (self.unlock_pw, self.unlock_kf, self.unlock_btn):
            w.set_sensitive(not busy)
        if busy:
            self.unlock_spinner.start()
            self.unlock_spinner.show()
            self.unlock_btn_lbl.set_text("Unlocking…")
        else:
            self.unlock_spinner.stop()
            self.unlock_spinner.hide()
            self.unlock_btn_lbl.set_text("Unlock")

    def do_unlock(self, allow_expensive_kdf=False):
        if not self.db_path:
            return
        pw = self.unlock_pw.get_text()
        kf = self.unlock_kf.get_text().strip() or None
        if kf and not os.path.isfile(kf):
            self.unlock_err.set_text("Key file not found.")
            return
        path = self.db_path
        doc = self.doc
        slot = dialogs.hwkey_slot(self.unlock_hw) if self.unlock_hw_row.get_visible() else 0
        challenge = hwkey.challenger(slot) if slot else None
        self.unlock_err.set_text("Touch your YubiKey if it blinks…" if slot else "")
        self._set_unlock_busy(True)
        self._typed_pw = None if self._unlock_via_touch else pw  # for the Touch ID offer

        def work():
            try:
                db = kdbx.Database.open(path, pw if (pw or not kf) else None, kf, allow_expensive_kdf, challenge)
                GLib.idle_add(self._unlock_done, db, kf, None, doc)
            except Exception as e:  # noqa
                GLib.idle_add(self._unlock_done, None, kf, e, doc)
        threading.Thread(target=work, daemon=True).start()

    def _unlock_done(self, db, kf, err, doc=None):
        self._set_unlock_busy(False)
        via_touch, self._unlock_via_touch = self._unlock_via_touch, False
        typed, self._typed_pw = self._typed_pw, None   # never kept beyond this point
        if doc is not None and doc is not self.doc:
            # the user switched to another tab while this one was unlocking
            if err is None and doc.page in self._docs:
                doc.db, doc.keyfile = db, kf
                self.config.add_recent(db.path, kf)
                self._update_tab(doc)
            return False
        if err is not None:
            if isinstance(err, kdbx.KdfTooExpensive):
                if self._confirm_expensive_kdf(err):
                    self._unlock_via_touch = via_touch
                    self.do_unlock(allow_expensive_kdf=True)
                    return False
                self.unlock_err.set_text("Not opened: the file asks for an unusually expensive unlock.")
            elif isinstance(err, kdbx.InvalidKey) and via_touch:
                self._touchid_disable(self.db_path)
                self.unlock_pw.set_text("")
                self.unlock_err.set_text("The password saved for Touch ID no longer opens this database (was the "
                                         "master key changed?). Type it once; Velkey will offer Touch ID again.")
                self.config.data.setdefault("touchid_declined", {}).pop(self.db_path, None)
            elif isinstance(err, kdbx.InvalidKey):
                self.unlock_err.set_text("Wrong master password, key file or hardware key.")
            elif isinstance(err, FileNotFoundError):
                self.unlock_err.set_text("File not found.")
            else:
                self.unlock_err.set_text(str(err) or err.__class__.__name__)
            self.unlock_pw.grab_focus()
            self.unlock_pw.select_region(0, -1)
            return False
        self.unlock_err.set_text("")
        self.unlock_pw.set_text("")
        self.keyfile = kf
        self._remember_hwkey(db)
        self.config.add_recent(db.path, kf)
        self.load_db(db)
        if typed and not via_touch:
            GLib.idle_add(lambda: (self._touchid_offer(db.path, typed), False)[1])
        if self._pending_autotype is not None:
            title = self._pending_autotype
            self._pending_autotype = None
            self.iconify()
            GLib.timeout_add(500, lambda: (self._global_autotype_with(title, ""), False)[1])
        return False

    def load_db(self, db):
        # read where the user was *before* anything is selected below
        pos = dict(self.config.get("positions", {}).get(db.path or "", {}))
        self._restoring = True
        if self.doc.db is not db:
            self.doc.pending, self.doc.dirty = [], False
        self.db = db
        self.db_path = db.path
        theme.clear_cache()
        self._otp_cache.clear()
        self.filter_mode = None
        self.current_group = None
        self.stack.set_visible_child_name("db")
        self.refresh_all()
        # back to where the user was: remembered by Velkey (even without saving),
        # else the group saved in the file (also written by KeePass / KeePassXC)
        for uid in (pos.get("group"), db.meta_get("LastSelectedGroup")):
            if uid and self._select_group_uuid(uid):
                break
        if self.selected_group() is None:
            self._select_group_uuid(db.root_group.uuid)
        if pos.get("entry"):
            self._select_entry_uuid(pos["entry"], scroll=not pos.get("top"))
        if pos.get("top"):
            self._scroll_entry_to_top(pos["top"])  # same rows on screen as before

        def restored():
            # the list scrolls once it is laid out; record positions again only after that
            self._restoring = False
            return False
        GLib.timeout_add(300, restored)
        self.entry_view.grab_focus()
        self.update_actions()

    MAX_POSITIONS = 30

    def _remember_position(self):
        """Note the group / entry on screen for this database (in Velkey's
        settings, written when Velkey closes or locks)."""
        if (self.db is None or not self.db_path or self._suspend_group_sel
                or getattr(self, "_restoring", False) or getattr(self, "_closing", False)):
            return
        g = self.current_group if self.filter_mode is None else None
        e = self.selected_entry()
        positions = self.config.data.setdefault("positions", {})
        positions.pop(self.db_path, None)  # newest last
        positions[self.db_path] = {"group": g.uuid if g is not None else "", "entry": e.uuid if e else "",
                                   "top": self._top_entry_uuid()}
        while len(positions) > self.MAX_POSITIONS:
            positions.pop(next(iter(positions)))

    def _top_entry_uuid(self):
        """The entry shown at the top of the list (where the user scrolled to)."""
        if not self.entry_view.get_realized() or not len(self.entry_store):
            return ""
        hit = self.entry_view.get_path_at_pos(0, 0)
        if hit is None:
            return ""
        path, _col, _x, cell_y = hit
        idx = path.get_indices()[0]
        height = self.entry_view.get_cell_area(path, None).height
        if height and cell_y > height / 2 and idx + 1 < len(self.entry_store):
            idx += 1  # the top row is mostly scrolled past: the next one is what the user sees
        return self.entry_store[idx][C_OBJ].uuid

    def _select_entry_uuid(self, uid, scroll=True):
        for row in self.entry_store:
            if row[C_OBJ].uuid == uid:
                sel = self.entry_view.get_selection()
                sel.unselect_all()
                sel.select_iter(row.iter)
                if scroll:
                    self.entry_view.scroll_to_cell(row.path, None, False, 0, 0)
                return True
        return False

    def _scroll_entry_to_top(self, uid):
        """Scroll so this entry is the first row shown (done once the list is laid out)."""
        for row in self.entry_store:
            if row[C_OBJ].uuid == uid:
                self.entry_view.scroll_to_cell(row.path, None, True, 0.0, 0.0)
                return True
        return False

    def open_database(self):
        fc = Gtk.FileChooserDialog(title="Open Database", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("KeePass databases (*.kdbx)")
        f.add_pattern("*.kdbx")
        f.add_pattern("*.KDBX")
        fc.add_filter(f)
        a = Gtk.FileFilter()
        a.set_name("All files")
        a.add_pattern("*")
        fc.add_filter(a)
        if self.db_path:
            fc.set_current_folder(os.path.dirname(self.db_path))
        if fc.run() == Gtk.ResponseType.OK:
            path = fc.get_filename()
            fc.destroy()
            self.open_path(path, confirmed=True)
            return
        fc.destroy()

    def open_path(self, path, confirmed=False):
        """Open `path` in its own tab (or switch to it if it is already open)."""
        self.present()
        found = self._find_doc(path)
        if found is not None:
            self._switch_to(found)
            return
        self._make_room()
        self.show_unlock(path)

    def new_database(self):
        fc = Gtk.FileChooserDialog(title="Create New Database", transient_for=self, action=Gtk.FileChooserAction.SAVE)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Create", Gtk.ResponseType.OK)
        fc.set_current_name("Database.kdbx")
        fc.set_do_overwrite_confirmation(True)
        r = fc.run()
        path = fc.get_filename()
        fc.destroy()
        if r != Gtk.ResponseType.OK or not path:
            return
        if not path.lower().endswith(".kdbx"):
            path += ".kdbx"
        d = dialogs.MasterKeyDialog(self, "Create Master Key",
                                    "Choose the master key for the new database. If you forget it, the "
                                    "database cannot be recovered.")
        res = d.get_result()
        d.destroy()
        if res is None:
            return
        pw, kf = res
        slot = d.slot
        if not self._hwkey_works(slot):
            return
        name = os.path.splitext(os.path.basename(path))[0]
        self.set_status("Touch your YubiKey if it blinks…" if slot else "Creating database…")
        while Gtk.events_pending():
            Gtk.main_iteration()
        try:
            db = kdbx.Database.create(path, pw, kf, name, hwkey.challenger(slot) if slot else None)
            db.save()
        except Exception as e:
            dialogs.error(self, "Could not create database", str(e))
            return
        self._make_room()
        self.keyfile = kf
        self._remember_hwkey(db)
        self.config.add_recent(path, kf)
        self.load_db(db)
        self.set_status("Database created", 4)

    def _ask_deletions(self, verb="closing"):
        """Unsaved deletions: ask whether to save them. 'save'/'discard'/'cancel'."""
        n = sum(1 for log in self.doc.pending for op in log.ops
                if op[0] == "detach" and op[1].tag in ("Entry", "Group", "Icon"))
        return dialogs.ask_save(
            self, "Save the deletion of %d %s before %s?" % (n, "item" if n == 1 else "items", verb),
            "If you don't save it, the deleted items stay in the database file (everything else is saved).",
            save_label="Save Deletion", discard_label="Keep Them")

    def confirm_close(self):
        """Ask to save changes. Returns False if the user cancelled."""
        if self.db is None or not self.db.modified:
            return True
        if self.doc.pending:
            r = self._ask_deletions()
            if r == "cancel":
                return False
            if r == "save":
                return self.save()
            # keep the deleted items: save everything else, if there is anything
            return not (self.doc.dirty and self.db.path) or self.save(quiet=True)
        if self.config.get("auto_save") and self.db.path:
            return self.save(quiet=True)
        r = dialogs.ask_save(self, "Save changes to \"%s\"?" % os.path.basename(self.db.path or "database"))
        if r == "save":
            return self.save()
        return r == "discard"

    def close_database(self):
        if not self.confirm_close():
            return
        if self.tabs.get_n_pages() > 1:
            doc = self.doc
            doc.db = None
            n = self.tabs.page_num(doc.page)
            self.tabs.remove_page(n)  # switches to the neighbouring tab
            del self._docs[doc.page]
            self._update_tab_bar()
            memory.release()
            return
        path = self.db_path
        self.show_unlock(path)
        self.unlock_card.set_visible(path is not None)
        memory.release()
