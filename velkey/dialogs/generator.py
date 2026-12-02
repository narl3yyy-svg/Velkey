"""Password generator dialog."""
import secrets
import string

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk, Pango  # noqa: E402

from .common import grid, key_label, quality_widget


# ---------------------------------------------------------------------------
# password generator
# ---------------------------------------------------------------------------
CHARSETS = [
    ("upper", "Upper-case (A, B, C, ...)", string.ascii_uppercase),
    ("lower", "Lower-case (a, b, c, ...)", string.ascii_lowercase),
    ("digits", "Digits (0, 1, 2, ...)", string.digits),
    ("minus", "Minus (-)", "-"),
    ("underline", "Underline (_)", "_"),
    ("space", "Space ( )", " "),
    ("special", "Special (!, $, %, &, ...)", "!\"#$%&'*+,./:;=?@\\^`|~"),
    ("brackets", "Brackets ([, ], {, }, (, ), <, >)", "[]{}()<>"),
]
LOOKALIKE = set("O0Il1|")


def generate_password(opts):
    pools = []
    for key, _label, chars in CHARSETS:
        if opts.get(key):
            pools.append(chars)
    if opts.get("custom"):
        pools.append(opts["custom"])
    if opts.get("exclude_lookalike"):
        pools = ["".join(c for c in p if c not in LOOKALIKE) for p in pools]
    pools = [p for p in pools if p]
    if not pools:
        return ""
    allchars = "".join(sorted(set("".join(pools))))
    length = max(1, int(opts.get("length", 20)))
    while True:
        pw = [secrets.choice(allchars) for _ in range(length)]
        # make sure every selected set is represented when possible
        if length < len(pools) or all(any(c in p for c in pw) for p in pools):
            return "".join(pw)


class GeneratorDialog(Gtk.Dialog):
    def __init__(self, parent, config, use_mode=True):
        super().__init__(title="Password Generator", transient_for=parent, modal=True)
        self.config = config
        # use_mode (opened from an entry): the box only shows an *example* with the
        # chosen settings; Use Password generates a fresh password that is never shown
        self.use_mode = use_mode
        self.set_default_size(520, -1)
        self.add_button("Close" if not use_mode else "Cancel", Gtk.ResponseType.CANCEL)
        if use_mode:
            b = self.add_button("Use Password", Gtk.ResponseType.OK)
            b.get_style_context().add_class("suggested-action")
        self.opts = config.get("gen")
        g = grid()
        self.out = Gtk.Entry()
        self.out.get_style_context().add_class("mono")
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_family_new("monospace"))
        attrs.insert(Pango.attr_scale_new(1.15))
        self.out.set_attributes(attrs)
        self.out.set_hexpand(True)
        regen = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        regen.set_tooltip_text("Generate again")
        regen.connect("clicked", lambda *_: self.regen())
        copyb = Gtk.Button.new_from_icon_name("edit-copy-symbolic", Gtk.IconSize.BUTTON)
        copyb.set_tooltip_text("Copy")
        copyb.connect("clicked", lambda *_: Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.out.get_text(), -1))
        row = Gtk.Box(spacing=6)
        row.pack_start(self.out, True, True, 0)
        row.pack_start(regen, False, False, 0)
        if not use_mode:
            row.pack_start(copyb, False, False, 0)
        else:
            self.out.set_editable(False)
            self.out.set_tooltip_text("Example only: not the password that will be saved")
            regen.set_tooltip_text("Show another example")
        g.attach(row, 0, 0, 2, 1)
        self.quality = quality_widget()
        g.attach(self.quality, 0, 1, 2, 1)
        if use_mode:
            note = Gtk.Label(xalign=0)
            note.set_line_wrap(True)
            note.get_style_context().add_class("dim")
            note.set_text("This is only an example of what your settings make. Use Password puts a new "
                          "password with these settings into the entry without showing it; the eye button "
                          "in the entry reveals it.")
            g.attach(note, 0, 5, 2, 1)
        self.out.connect("changed", lambda e: self.quality.update(e.get_text()))

        g.attach(key_label("Length"), 0, 2, 1, 1)
        lrow = Gtk.Box(spacing=8)
        self.length_adj = Gtk.Adjustment(value=self.opts.get("length", 20), lower=4, upper=128, step_increment=1)
        scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=self.length_adj)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        spin = Gtk.SpinButton(adjustment=self.length_adj)
        lrow.pack_start(scale, True, True, 0)
        lrow.pack_start(spin, False, False, 0)
        g.attach(lrow, 1, 2, 1, 1)
        self.length_adj.connect("value-changed", lambda *_: self.regen())

        sets = Gtk.Grid()
        sets.set_column_spacing(18)
        sets.set_row_spacing(6)
        self.checks = {}
        for i, (key, label, _c) in enumerate(CHARSETS):
            cb = Gtk.CheckButton(label=label)
            cb.set_active(bool(self.opts.get(key)))
            cb.connect("toggled", lambda *_: self.regen())
            self.checks[key] = cb
            sets.attach(cb, i % 2, i // 2, 1, 1)
        self.lookalike = Gtk.CheckButton(label="Exclude look-alike characters (O, 0, I, l, 1, |)")
        self.lookalike.set_active(bool(self.opts.get("exclude_lookalike")))
        self.lookalike.connect("toggled", lambda *_: self.regen())
        sets.attach(self.lookalike, 0, 4, 2, 1)
        g.attach(key_label("Characters"), 0, 3, 1, 1)
        g.attach(sets, 1, 3, 1, 1)
        g.attach(key_label("Also use"), 0, 4, 1, 1)
        self.custom = Gtk.Entry()
        self.custom.set_placeholder_text("additional characters")
        self.custom.set_text(self.opts.get("custom", ""))
        self.custom.connect("changed", lambda *_: self.regen())
        g.attach(self.custom, 1, 4, 1, 1)
        self.get_content_area().add(g)
        self.regen()
        self.show_all()

    def collect(self):
        o = {k: cb.get_active() for k, cb in self.checks.items()}
        o["length"] = int(self.length_adj.get_value())
        o["exclude_lookalike"] = self.lookalike.get_active()
        o["custom"] = self.custom.get_text()
        return o

    def regen(self):
        self.opts = self.collect()
        self.out.set_text(generate_password(self.opts))

    def result(self):
        opts = self.collect()
        self.config.set("gen", opts)
        if not self.use_mode:
            return self.out.get_text()
        example = self.out.get_text()
        for _ in range(20):  # a new password, never the example that was on screen
            pw = generate_password(opts)
            if pw != example:
                return pw
        return pw
