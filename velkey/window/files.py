"""Saving, merging, export / import and copying entries between databases."""
import base64
import csv
import os
import re
import shutil
import threading
import time

from gi.repository import GLib, Gdk, Gtk

from .. import dialogs, hwkey, kdbx, merge, otp


class FilesMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ================================================================== save
    def save(self, quiet=False, keep_deletions=None):
        """Save the current tab. Unsaved deletions are only written by an
        explicit save (Ctrl+S, or answering Save); automatic saves leave them out."""
        keep = quiet if keep_deletions is None else keep_deletions
        db = self.db
        if db is None:
            return False
        if not db.path:
            return self.save_as()
        merged = None
        try:
            if db.changed_on_disk():
                if quiet:
                    msg = ("Not saved automatically: “%s” was changed by another program since Velkey opened it. "
                           "Press Ctrl+S to merge the changes or choose what to do." % os.path.basename(db.path))
                    self.set_status(msg, 15)
                    self.app.notify("Velkey", msg)
                    return False
                choice = dialogs.ask_changed_on_disk(self, os.path.basename(db.path))
                if choice == "cancel":
                    return False
                if choice == "merge":
                    merged = self._merge_from_disk(db)
                    if merged is None:
                        return False
            if self.config.get("backup_on_save") and db.path not in self._backed_up and os.path.exists(db.path):
                shutil.copy2(db.path, db.path + ".bak")
                self._backed_up.add(db.path)
            if db._transformed is None:
                self._run_busy("Touch your hardware key if it blinks…" if db.uses_hardware_key else "Deriving key…",
                               lambda: db._derive(), lambda r: setattr(db, "_transformed", r))
            cur = self.selected_group()
            if cur is not None:
                kdbx._set_text(db.meta, "LastSelectedGroup", cur.uuid)
            if keep and self.doc.pending:
                kdbx.save_without(db, self.doc.pending)
            else:
                db.save()
                self.doc.pending = []
            self.doc.dirty = False
        except Exception as e:
            dialogs.error(self, "Saving failed", str(e))
            return False
        self.update_title()
        if self.doc.pending:
            self.set_status("Saved, except the deletion (Ctrl+S saves it, Ctrl+Z undoes it)", 6)
        elif merged is not None:
            self.set_status("Merged with the changes on disk (%s) and saved" % merged.summary(), 8)
        else:
            self.set_status("Saved", 3)
        return True

    def _open_other(self, opener):
        """Run opener(allow_expensive_kdf) busily; asks before an unusually
        expensive unlock. Returns the Database, or None if declined."""
        box = {}
        try:
            self._run_busy("Opening…", lambda: opener(False), lambda d: box.setdefault("db", d))
        except kdbx.KdfTooExpensive as e:
            if not self._confirm_expensive_kdf(e):
                return None
            self._run_busy("Opening…", lambda: opener(True), lambda d: box.setdefault("db", d))
        finally:
            self._default_status()
        return box.get("db")

    def _merge_from_disk(self, db):
        """Merge what another program saved into `db`. Returns the report, or
        None (after telling the user why) if the file could not be read."""
        try:
            other = self._open_other(lambda allow: kdbx.Database.open_like(db, None, allow))
        except kdbx.InvalidKey:
            dialogs.error(self, "Could not merge",
                          "The file on disk now opens with a different master password or key file. "
                          "Use File → Merge From Database… and enter its key, or save with Overwrite.")
            return None
        except Exception as e:
            dialogs.error(self, "Could not merge", str(e))
            return None
        if other is None:
            return None
        report = merge.merge(db, other)
        self.refresh_all()
        return report

    def merge_from_database(self):
        if self.db is None:
            return
        fc = Gtk.FileChooserDialog(title="Merge From Database", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Merge", Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("KeePass databases (*.kdbx)")
        flt.add_pattern("*.kdbx")
        fc.add_filter(flt)
        r = fc.run()
        path = fc.get_filename()
        fc.destroy()
        if r != Gtk.ResponseType.OK or not path:
            return
        src, err = None, ""
        while src is None:
            res = dialogs.ask_key(self, path, err)
            if res is None:
                return
            pw, kf, slot = res
            cr = hwkey.challenger(slot) if slot else None
            try:
                src = self._open_other(lambda allow: kdbx.Database.open(path, pw if (pw or not kf) else None, kf, allow, cr))
                if src is None:
                    return
            except kdbx.InvalidKey:
                err = "Wrong password or key file."
            except Exception as e:
                dialogs.error(self, "Could not open the file", str(e))
                return
        report = merge.merge(self.db, src)
        if report.changed or self.db.modified:
            self.changed()
        dialogs.message(self, "Merged “%s”" % os.path.basename(path),
                        report.summary()[:1].upper() + report.summary()[1:] + ". "
                        + ("Save to write the result." if not self.config.get("auto_save") else ""))

    def _autosave_entry(self):
        """After Add / Edit → OK."""
        if self.db is not None and self.db.path and self.config.get("autosave_entries") \
                and not self.config.get("auto_save"):  # auto_save already saves in changed()
            self.save(quiet=True)

    def undo_delete(self):
        if self.db is None:
            return
        if not self.doc.pending:
            self.set_status("Nothing to undo", 3)
            return
        log = self.doc.pending.pop()
        log.revert()
        self.db.modified = bool(self.doc.pending) or self.doc.dirty
        self.refresh_all()
        self.update_title()
        self.set_status("Deletion undone" + ("" if self.db.modified else " (the file already has these items)"), 5)

    def _remember_hwkey(self, db):
        """Remember which YubiKey slot opens this file (not a secret)."""
        slots = self.config.get("hwkey_slots", {})
        slot = getattr(db._challenge, "slot", 0) if db.uses_hardware_key else 0
        if slot:
            slots[db.path] = slot
        else:
            slots.pop(db.path, None)
        self.config.data["hwkey_slots"] = slots

    def _hwkey_works(self, slot):
        """Try the key once before it protects a database, so a slot that is
        not set up can't lock anyone out."""
        if not slot:
            return True
        try:
            self._run_busy("Touch your YubiKey if it blinks…", lambda: hwkey.challenge(slot, os.urandom(32)),
                           lambda _r: None)
            return True
        except hwkey.HwKeyError as e:
            dialogs.error(self, "The hardware key did not work", str(e))
            return False
        finally:
            self._default_status()

    def _confirm_expensive_kdf(self, err):
        """A file whose unauthenticated header asks for huge memory / time:
        only go on if the user says so."""
        return dialogs.confirm(
            self, "This database asks for an unusually expensive unlock",
            "It wants " + ", ".join(err.reasons) + ". No normal KeePass database needs that; a damaged or "
            "deliberately crafted file could freeze your computer or run it out of memory. "
            "Only continue if you made this file yourself with these settings.",
            ok_label="Unlock Anyway", destructive=True)

    def _run_busy(self, text, fn, done):
        """Run fn in a thread while keeping the UI alive (blocking caller)."""
        res = {}

        def work():
            try:
                res["v"] = fn()
            except Exception as e:  # noqa
                res["e"] = e
        self.set_status(text)
        win = self.get_window()
        if win:
            win.set_cursor(Gdk.Cursor.new_from_name(Gdk.Display.get_default(), "wait"))
        t = threading.Thread(target=work, daemon=True)
        t.start()
        while t.is_alive():
            Gtk.main_iteration_do(False)
            time.sleep(0.01)
        if win:
            win.set_cursor(None)
        if "e" in res:
            raise res["e"]
        done(res["v"])

    def save_as(self):
        if self.db is None:
            return False
        fc = Gtk.FileChooserDialog(title="Save Database As", transient_for=self, action=Gtk.FileChooserAction.SAVE)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        fc.set_do_overwrite_confirmation(True)
        fc.set_current_name(os.path.basename(self.db.path or "Database.kdbx"))
        if self.db.path:
            fc.set_current_folder(os.path.dirname(self.db.path))
        r = fc.run()
        path = fc.get_filename()
        fc.destroy()
        if r != Gtk.ResponseType.OK or not path:
            return False
        if not path.lower().endswith(".kdbx"):
            path += ".kdbx"
        try:
            self.db.file_mtime = None
            self.db.save(path)
            self.doc.pending, self.doc.dirty = [], False
        except Exception as e:
            dialogs.error(self, "Saving failed", str(e))
            return False
        self.db_path = path
        self.config.add_recent(path, self.keyfile)
        self.update_title()
        self.set_status("Saved as %s" % path, 4)
        return True

    def export_csv(self):
        if self.db is None:
            return
        if not dialogs.confirm(self, "Export to unencrypted CSV?",
                               "All passwords will be written in plain text. Anyone with access to the "
                               "file can read them. Delete it securely when you are done.", "Export",
                               destructive=True):
            return
        fc = Gtk.FileChooserDialog(title="Export CSV", transient_for=self, action=Gtk.FileChooserAction.SAVE)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Export", Gtk.ResponseType.OK)
        fc.set_current_name("export.csv")
        fc.set_do_overwrite_confirmation(True)
        r = fc.run()
        path = fc.get_filename()
        fc.destroy()
        if r != Gtk.ResponseType.OK:
            return
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["Group", "Title", "Username", "Password", "URL", "Notes", "TOTP", "Last Modified"])
                for e in self.db.all_entries():
                    p = e.parent
                    cfg = otp.from_entry(e)
                    uri = ""
                    if cfg:
                        uri = "otpauth://totp/%s?secret=%s&period=%d&digits=%d&algorithm=%s" % (
                            GLib.uri_escape_string(e.title, None, False),
                            base64.b32encode(cfg.secret).decode().rstrip("="), cfg.period, cfg.digits, cfg.algo)
                    w.writerow([p.path() if p else "", e.title, e.username, e.password, e.url, e.notes, uri,
                                dialogs.fmt_dt(e.modified)])
            self.set_status("Exported to %s" % path, 5)
        except OSError as ex:
            dialogs.error(self, "Export failed", str(ex))

    # ===================================================== entries <-> files / tabs
    def _doc_name(self, d):
        if d.db is not None and d.db.name:
            return d.db.name
        return os.path.splitext(os.path.basename(d.path or "New Database"))[0]

    def _target_group(self):
        g = self.selected_group() if self.filter_mode is None else None
        rb = self.db.recycle_bin()
        if g is None or (rb is not None and g.is_descendant_of(rb)):
            g = self.db.root_group
        return g

    def _skip_duplicates(self, entries, db, db_name):
        """Warn when `db` already has some of `entries`. Returns the entries to
        copy (all, or only the new ones), or None if the user cancelled."""
        dups = kdbx.find_duplicates(entries, db)
        if not dups:
            return entries
        n, total = len(dups), len(entries)
        d = dialogs.make_dialog(self, "Already in this database", ok_label=None, width=560)  # has Cancel
        d.add_button("Import All Anyway" if n < total else "Import Anyway", 1)
        if n < total:
            skip = d.add_button("Skip Duplicates", Gtk.ResponseType.OK)
            skip.get_style_context().add_class("suggested-action")
            d.set_default_response(Gtk.ResponseType.OK)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)
        head = Gtk.Label(xalign=0)
        head.set_line_wrap(True)
        if n == total:
            text = ("<b>“%s” already has %s.</b>" %
                    (GLib.markup_escape_text(db_name), "this entry" if n == 1 else "all %d of these entries" % n))
        else:
            text = ("<b>%d of the %d entries are already in “%s”.</b>\nSkip them and add only the %d new %s?" %
                    (n, total, GLib.markup_escape_text(db_name), total - n,
                     "entry" if total - n == 1 else "entries"))
        head.set_markup(text)
        box.pack_start(head, False, False, 0)
        lines = []
        for e, have, same in dups:
            where = have.parent.path() if have.parent is not None else db_name
            what = "same password" if same else "same entry, but different details (maybe an older or newer password)"
            lines.append("•  <b>%s</b>  %s\n    <span alpha='70%%'>in %s · %s</span>" % (
                GLib.markup_escape_text(e.title or "(no title)"),
                GLib.markup_escape_text("(%s)" % e.username if e.username else ""),
                GLib.markup_escape_text(where), what))
        lst = Gtk.Label(xalign=0, yalign=0)
        lst.set_markup("\n".join(lines))
        lst.set_selectable(True)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_min_content_height(min(60 + 44 * n, 260))
        sw.add(lst)
        box.pack_start(sw, True, True, 0)
        d.get_content_area().add(box)
        d.show_all()
        r = d.run()
        d.destroy()
        if r == 1:
            return entries
        if r == Gtk.ResponseType.OK:
            skip = {id(e.el) for e, _h, _s in dups}
            return [e for e in entries if id(e.el) not in skip]
        return None

    def export_entries(self):
        """Save the selected entries to a new, password-protected .kdbx file."""
        entries = self.selected_entries()
        if not entries or self.db is None:
            return
        fc = Gtk.FileChooserDialog(title="Export Entries", transient_for=self, action=Gtk.FileChooserAction.SAVE)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Export", Gtk.ResponseType.OK)
        fc.set_do_overwrite_confirmation(True)
        name = entries[0].title if len(entries) == 1 and entries[0].title else "Exported entries"
        fc.set_current_name(re.sub(r'[\\/:*?"<>|]+', "_", name) + ".kdbx")
        if self.db_path:
            fc.set_current_folder(os.path.dirname(self.db_path))
        r = fc.run()
        path = fc.get_filename()
        fc.destroy()
        if r != Gtk.ResponseType.OK or not path:
            return
        if not path.lower().endswith(".kdbx"):
            path += ".kdbx"
        if self._find_doc(path) is not None:
            dialogs.error(self, "That database is open", "Choose a new file name for the exported entries.")
            return
        d = dialogs.MasterKeyDialog(self, "Protect the Exported File",
                                    "The exported file is encrypted. Choose a password for it: you will need "
                                    "it to import %s into another database." %
                                    ("the entry" if len(entries) == 1 else "the %d entries" % len(entries)), hardware_key=False)
        res = d.get_result()
        d.destroy()
        if res is None:
            return
        pw, kf = res
        try:
            self._run_busy("Exporting…", lambda: kdbx.export_entries(entries, path, pw, kf), lambda _r: None)
            os.chmod(path, 0o600)
        except Exception as e:
            dialogs.error(self, "Export failed", str(e))
            return
        self.set_status("Exported %d %s to %s" % (len(entries), "entry" if len(entries) == 1 else "entries",
                                                  path.replace(os.path.expanduser("~"), "~")), 8)

    def import_entries(self):
        """Copy the entries of another .kdbx file into the selected group."""
        if self.db is None:
            return
        fc = Gtk.FileChooserDialog(title="Import Entries", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("KeePass databases (*.kdbx)")
        f.add_pattern("*.kdbx")
        f.add_pattern("*.KDBX")
        fc.add_filter(f)
        if self.db_path:
            fc.set_current_folder(os.path.dirname(self.db_path))
        r = fc.run()
        path = fc.get_filename()
        fc.destroy()
        if r != Gtk.ResponseType.OK or not path:
            return
        open_doc = self._find_doc(path)
        if open_doc is not None and open_doc.db is not None:
            src = open_doc.db  # already unlocked in a tab
        else:
            src = None
            err = ""
            while src is None:
                res = dialogs.ask_key(self, path, err)
                if res is None:
                    return
                pw, kf, slot = res
                cr = hwkey.challenger(slot) if slot else None
                try:
                    box = {}
                    opener = lambda allow=False: kdbx.Database.open(path, pw if (pw or not kf) else None, kf, allow, cr)
                    try:
                        self._run_busy("Opening…", opener, lambda db: box.setdefault("db", db))
                    except kdbx.KdfTooExpensive as e:
                        if not self._confirm_expensive_kdf(e):
                            return
                        self._run_busy("Opening…", lambda: opener(True), lambda db: box.setdefault("db", db))
                    src = box["db"]
                except kdbx.InvalidKey:
                    err = "Wrong password or key file."
                except Exception as e:
                    dialogs.error(self, "Could not open the file", str(e))
                    return
                finally:
                    self._default_status()
        if src is self.db:
            dialogs.error(self, "That is this database", "Choose another file to import from.")
            return
        entries = src.all_entries()
        if not entries:
            dialogs.message(self, "Nothing to import", "The file has no entries.")
            return
        target = self._target_group()
        entries = self._skip_duplicates(entries, self.db, self._doc_name(self.doc))
        if not entries:
            if entries is not None:
                self.set_status("Nothing imported", 6)
            return
        copies = kdbx.copy_entries(entries, target)
        self.changed()
        if len(copies) == 1:
            self._select_group_uuid(copies[0].parent.uuid)
            self._select_entry_el(copies[0].el)
        self.set_status("Imported %d %s into “%s”" % (len(copies), "entry" if len(copies) == 1 else "entries",
                                                    target.name), 8)

    def copy_to_other_database(self):
        others = [d for d in self.docs() if d is not self.doc and d.db is not None]
        if not self.selected_entries():
            return
        if not others:
            dialogs.message(self, "No other database is open",
                            "Open the other database (File → Open), unlock it, then come back to this tab "
                            "and copy the entry again. To move entries between computers, use "
                            "Entry → Export Selected Entries instead.")
            return
        if len(others) == 1:
            self.copy_to_database(others[0])
            return
        m = Gtk.Menu()
        for d in others:
            mi = Gtk.MenuItem(label=self._doc_name(d))
            mi.connect("activate", lambda _m, d=d: self.copy_to_database(d))
            m.append(mi)
        m.attach_to_widget(self.entry_view, None)
        m.show_all()
        m.popup_at_widget(self.entry_view, Gdk.Gravity.NORTH, Gdk.Gravity.NORTH, None)

    def copy_to_database(self, doc):
        entries = self.selected_entries()
        if not entries or doc.db is None or doc is self.doc:
            return
        entries = self._skip_duplicates(entries, doc.db, self._doc_name(doc))
        if not entries:
            return
        copies = kdbx.copy_entries(entries, doc.db.root_group)
        self._save_other(doc)
        self._update_tab(doc)
        self.set_status("Copied %d %s to “%s”" % (len(copies), "entry" if len(copies) == 1 else "entries",
                                                self._doc_name(doc)), 8)
