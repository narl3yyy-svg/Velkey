"""The entry details pane."""

from gi.repository import GLib, Gtk, Pango

from .. import autotype, dialogs, otp, theme
from .common import MASK


class DetailsMixin:
    """Part of MainWindow (see window/__init__.py)."""

    def _clear_details(self):
        self._details_otp = None
        for c in self.details.get_children():
            c.destroy()  # not just remove(): destroy drops the signal handlers, which hold the entry

    def _show_details(self, e):
        self._clear_details()
        if e is None or self.db is None:
            if self.db is not None and self.current_group is not None and self.filter_mode is None:
                g = self.current_group
                h = Gtk.Label(label=g.name, xalign=0)
                h.get_style_context().add_class("heading")
                self.details.pack_start(h, False, False, 0)
                info = Gtk.Label(label="%d entries  ·  %d groups%s" % (
                    len(g.entries), len(g.groups), ("\n\n" + g.notes) if g.notes else ""), xalign=0)
                info.get_style_context().add_class("dim")
                info.set_line_wrap(True)
                info.set_selectable(True)
                self.details.pack_start(info, False, False, 6)
                self.details.show_all()
            return
        top = Gtk.Box(spacing=10)
        img = Gtk.Image.new_from_pixbuf(theme.node_icon(e, 32))
        top.pack_start(img, False, False, 0)
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        h = Gtk.Label(label=e.title or "(untitled)", xalign=0)
        h.get_style_context().add_class("heading")
        h.set_selectable(True)
        h.set_ellipsize(Pango.EllipsizeMode.END)
        tb.pack_start(h, False, False, 0)
        p = e.parent
        sub = Gtk.Label(label=p.path() if p else "", xalign=0)
        sub.get_style_context().add_class("dim")
        sub.set_ellipsize(Pango.EllipsizeMode.START)
        tb.pack_start(sub, False, False, 0)
        top.pack_start(tb, True, True, 0)
        if e.tags:
            for t in e.tags[:6]:
                c = Gtk.Label(label=t)
                c.get_style_context().add_class("chip")
                c.set_valign(Gtk.Align.CENTER)
                top.pack_end(c, False, False, 0)
        self.details.pack_start(top, False, False, 0)

        g = Gtk.Grid()
        g.set_column_spacing(14)
        g.set_row_spacing(6)
        g.set_margin_top(12)
        row = [0]

        def add(label, value, secret=False, copy=None, link=False, widget=None):
            k = Gtk.Label(label=label, xalign=1)
            k.get_style_context().add_class("key")
            k.set_valign(Gtk.Align.START)
            g.attach(k, 0, row[0], 1, 1)
            if widget is None:
                v = Gtk.Label(xalign=0)
                v.set_selectable(True)
                v.set_line_wrap(True)
                v.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                v.set_hexpand(True)
                v.get_style_context().add_class("value")
                if link and value:
                    href = value if "://" in value else "https://" + value
                    v.set_markup('<a href="%s">%s</a>' % (GLib.markup_escape_text(href),
                                                          GLib.markup_escape_text(value)))
                    v.connect("activate-link", lambda _l, _u: (self.open_url(e), True)[1])
                else:
                    v.set_text(MASK if (secret and value) else value)
                widget = v
                if secret and value:
                    eye = Gtk.Button.new_from_icon_name("view-reveal-symbolic", Gtk.IconSize.MENU)
                    eye.get_style_context().add_class("flat")
                    eye.set_tooltip_text("Show / hide")

                    def toggle(_b, lab=v, val=value):
                        lab.set_text(val if lab.get_text() == MASK else MASK)
                    eye.connect("clicked", toggle)
                    v.set_hexpand(False)
                    box = Gtk.Box(spacing=4)
                    box.set_hexpand(True)
                    box.pack_start(v, False, False, 0)
                    box.pack_start(eye, False, False, 0)
                    widget = box
            if copy:
                cb = Gtk.Button.new_from_icon_name("edit-copy-symbolic", Gtk.IconSize.MENU)
                cb.get_style_context().add_class("flat")
                cb.set_tooltip_text("Copy")
                cb.set_valign(Gtk.Align.START)
                cb.connect("clicked", lambda _b: copy())
                box = Gtk.Box(spacing=4)
                box.pack_start(widget, True, True, 0)
                box.pack_start(cb, False, False, 0)
                widget = box
            g.attach(widget, 1, row[0], 1, 1)
            row[0] += 1

        hide = self.config.get("hide_passwords")
        if e.username:
            add("User name", autotype.resolve_refs(self.db, e.username), copy=self.copy_username)
        if e.password:
            add("Password", autotype.resolve_refs(self.db, e.password), secret=hide, copy=self.copy_password)
        cfg = otp.from_entry(e)
        if cfg:
            ob = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            ol = Gtk.Label(xalign=0)
            ol.get_style_context().add_class("otp-code")
            ol.set_selectable(True)
            pb = Gtk.ProgressBar()
            pb.set_size_request(120, -1)
            pb.set_halign(Gtk.Align.START)
            ob.pack_start(ol, False, False, 0)
            ob.pack_start(pb, False, False, 0)
            self._details_otp = (ol, pb, cfg)
            c = cfg.code()
            ol.set_text(c[:3] + " " + c[3:] if len(c) == 6 else c)
            pb.set_fraction(cfg.remaining() / cfg.period)
            add("TOTP", None, widget=ob, copy=self.copy_otp)
        if e.url:
            add("URL", e.url, link=True, copy=self.copy_url)
        if e.expires:
            add("Expires", dialogs.fmt_dt(e.expiry_time) + ("  (expired)" if e.is_expired else ""))
        for k, v, prot in e.custom_fields():
            if k in otp.OTP_FIELDS or k.startswith("KPEX_") or k.startswith("KPH:"):
                continue
            add(k, v, secret=prot, copy=lambda v=v, k=k: self.copy(v, k))
        atts = e.attachments()
        if atts:
            add("Attachments", ", ".join(n for n, _d in atts))
        add("Modified", dialogs.fmt_dt(e.modified))
        add("Created", dialogs.fmt_dt(e.created))
        if e.notes:
            add("Notes", e.notes)
        self.details.pack_start(g, False, False, 0)
        self.details.show_all()
        self._tick()
