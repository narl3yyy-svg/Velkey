"""Database settings dialog."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from .. import kdbx
from .common import grid, key_label, text_view, tv_text


# ---------------------------------------------------------------------------
# database settings
# ---------------------------------------------------------------------------
class DatabaseSettingsDialog(Gtk.Dialog):
    def __init__(self, parent, db):
        super().__init__(title="Database Settings", transient_for=parent, modal=True)
        self.db = db
        self.set_default_size(560, 460)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok = self.add_button("OK", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        nb = Gtk.Notebook()
        g = grid()
        g.attach(key_label("Database name"), 0, 0, 1, 1)
        self.name = Gtk.Entry()
        self.name.set_text(db.meta_get("DatabaseName"))
        self.name.set_hexpand(True)
        g.attach(self.name, 1, 0, 1, 1)
        dl = key_label("Description")
        dl.set_valign(Gtk.Align.START)
        g.attach(dl, 0, 1, 1, 1)
        sw, self.desc = text_view(db.meta_get("DatabaseDescription"), height=90)
        g.attach(sw, 1, 1, 1, 1)
        g.attach(key_label("Default user name"), 0, 2, 1, 1)
        self.defuser = Gtk.Entry()
        self.defuser.set_text(db.meta_get("DefaultUserName"))
        g.attach(self.defuser, 1, 2, 1, 1)
        g.attach(key_label("Format"), 0, 3, 1, 1)
        fl = Gtk.Label(label="KDBX %d.%d  (saved as KDBX 4.1)" % db.version, xalign=0)
        fl.get_style_context().add_class("dim")
        g.attach(fl, 1, 3, 1, 1)
        nb.append_page(g, Gtk.Label(label="General"))

        g = grid()
        g.attach(key_label("Encryption"), 0, 0, 1, 1)
        self.cipher = Gtk.ComboBoxText()
        self.cipher.append("aes", "AES-256 (recommended)")
        self.cipher.append("chacha", "ChaCha20 (256-bit)")
        self.cipher.set_active_id("chacha" if db.cipher == kdbx.CIPHER_CHACHA else "aes")
        self.cipher.set_hexpand(True)
        g.attach(self.cipher, 1, 0, 1, 1)
        k = db.kdf_settings()
        g.attach(key_label("Key derivation"), 0, 1, 1, 1)
        self.kdf = Gtk.ComboBoxText()
        self.kdf.append("argon2d", "Argon2d (recommended)")
        self.kdf.append("argon2id", "Argon2id")
        self.kdf.append("aes", "AES-KDF")
        self.kdf.set_active_id({kdbx.KDF_ARGON2D: "argon2d", kdbx.KDF_ARGON2ID: "argon2id"}.get(k["uuid"], "aes"))
        g.attach(self.kdf, 1, 1, 1, 1)
        self.iter_lbl = key_label("Iterations")
        g.attach(self.iter_lbl, 0, 2, 1, 1)
        self.iters = Gtk.SpinButton.new_with_range(1, 1 << 40, 1)
        self.iters.set_value(k["rounds"] if k["uuid"] == kdbx.KDF_AES else k["iterations"])
        g.attach(self.iters, 1, 2, 1, 1)
        self.mem_lbl = key_label("Memory (MiB)")
        g.attach(self.mem_lbl, 0, 3, 1, 1)
        self.mem = Gtk.SpinButton.new_with_range(1, 1 << 20, 1)
        self.mem.set_value(max(1, k["memory"] // (1024 * 1024)))
        g.attach(self.mem, 1, 3, 1, 1)
        self.par_lbl = key_label("Parallelism")
        g.attach(self.par_lbl, 0, 4, 1, 1)
        self.par = Gtk.SpinButton.new_with_range(1, 64, 1)
        self.par.set_value(k["parallelism"])
        g.attach(self.par, 1, 4, 1, 1)
        test = Gtk.Button(label="Benchmark 1-second delay")
        test.connect("clicked", self._bench)
        test.set_halign(Gtk.Align.START)
        g.attach(test, 1, 5, 1, 1)
        g.attach(key_label("Compression"), 0, 6, 1, 1)
        self.gzip = Gtk.CheckButton(label="GZip")
        self.gzip.set_active(db.compression == 1)
        g.attach(self.gzip, 1, 6, 1, 1)
        self._kdf_kind = self.kdf.get_active_id()
        self.kdf.connect("changed", self._kdf_changed)
        nb.append_page(g, Gtk.Label(label="Security"))

        g = grid()
        self.rb = Gtk.CheckButton(label="Use a recycle bin")
        self.rb.set_active(kdbx._bool(db.meta_get("RecycleBinEnabled", "True"), True))
        g.attach(self.rb, 0, 0, 2, 1)
        items, size = db.history_limits()
        self.hist_items_cb = Gtk.CheckButton(label="Limit history items per entry")
        self.hist_items_cb.set_active(items >= 0)
        g.attach(self.hist_items_cb, 0, 1, 1, 1)
        self.hist_items = Gtk.SpinButton.new_with_range(0, 10000, 1)
        self.hist_items.set_value(items if items >= 0 else 10)
        g.attach(self.hist_items, 1, 1, 1, 1)
        self.hist_size_cb = Gtk.CheckButton(label="Limit history size per entry (MiB)")
        self.hist_size_cb.set_active(size >= 0)
        g.attach(self.hist_size_cb, 0, 2, 1, 1)
        self.hist_size = Gtk.SpinButton.new_with_range(1, 10000, 1)
        self.hist_size.set_value(max(1, size // 1048576) if size >= 0 else 6)
        g.attach(self.hist_size, 1, 2, 1, 1)
        nb.append_page(g, Gtk.Label(label="Recycle Bin & History"))
        self.get_content_area().pack_start(nb, True, True, 0)
        self.show_all()
        self._kdf_vis()

    def _kdf_changed(self, combo):
        new = combo.get_active_id()
        if (new == "aes") != (self._kdf_kind == "aes"):
            self.iters.set_value(600000 if new == "aes" else 10)
        self._kdf_kind = new
        self._kdf_vis()

    def _kdf_vis(self):
        argon = self.kdf.get_active_id() != "aes"
        for w in (self.mem, self.mem_lbl, self.par, self.par_lbl):
            w.set_visible(argon)
        self.iter_lbl.set_text("Iterations" if argon else "Transform rounds")

    def _bench(self, *_):
        import time
        from .. import crypto
        win = self.get_window()
        win.set_cursor(Gdk.Cursor.new_from_name(Gdk.Display.get_default(), "wait"))
        while Gtk.events_pending():
            Gtk.main_iteration()
        k = bytes(32)
        if self.kdf.get_active_id() == "aes":
            t = time.time()
            crypto.aes_kdf(k, k, 1000000)
            dt = time.time() - t
            self.iters.set_value(int(1000000 / max(dt, 1e-3)))
        else:
            mem = int(self.mem.get_value()) * 1024
            par = int(self.par.get_value())
            t = time.time()
            crypto.argon2(k, k, 2, mem, par, variant="id" if self.kdf.get_active_id() == "argon2id" else "d")
            dt = (time.time() - t) / 2
            self.iters.set_value(max(2, int(1.0 / max(dt, 1e-3))))
        win.set_cursor(None)

    def apply(self):
        db = self.db
        if self.name.get_text() != db.meta_get("DatabaseName"):
            db.meta_set("DatabaseName", self.name.get_text(), "DatabaseNameChanged")
        if tv_text(self.desc) != db.meta_get("DatabaseDescription"):
            db.meta_set("DatabaseDescription", tv_text(self.desc), "DatabaseDescriptionChanged")
        if self.defuser.get_text() != db.meta_get("DefaultUserName"):
            db.meta_set("DefaultUserName", self.defuser.get_text(), "DefaultUserNameChanged")
        cipher = kdbx.CIPHER_CHACHA if self.cipher.get_active_id() == "chacha" else kdbx.CIPHER_AES
        if cipher != db.cipher:
            db.cipher = cipher
            db.modified = True
        comp = 1 if self.gzip.get_active() else 0
        if comp != db.compression:
            db.compression = comp
            db.modified = True
        kid = {"argon2d": kdbx.KDF_ARGON2D, "argon2id": kdbx.KDF_ARGON2ID, "aes": kdbx.KDF_AES}[self.kdf.get_active_id()]
        k = db.kdf_settings()
        it = int(self.iters.get_value())
        if kid == kdbx.KDF_AES:
            if k["uuid"] != kid or k["rounds"] != it:
                db.set_kdf(kid, rounds=it)
        else:
            mem = int(self.mem.get_value()) * 1024 * 1024
            par = int(self.par.get_value())
            if k["uuid"] != kid or k["iterations"] != it or k["memory"] != mem or k["parallelism"] != par:
                db.set_kdf(kid, iterations=it, memory=mem, parallelism=par)
        rb = "True" if self.rb.get_active() else "False"
        if rb != db.meta_get("RecycleBinEnabled", "True"):
            db.meta_set("RecycleBinEnabled", rb, "RecycleBinChanged")
        hi = str(int(self.hist_items.get_value())) if self.hist_items_cb.get_active() else "-1"
        hs = str(int(self.hist_size.get_value()) * 1048576) if self.hist_size_cb.get_active() else "-1"
        if hi != db.meta_get("HistoryMaxItems") or hs != db.meta_get("HistoryMaxSize"):
            db.meta_set("HistoryMaxItems", hi)
            db.meta_set("HistoryMaxSize", hs)
            for e in db.all_entries(include_recycle=True):
                e.trim_history()
