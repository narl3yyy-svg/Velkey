"""Small shared dialog helpers: message boxes, entries, lists, dates."""
import datetime

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from .. import health


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def message(parent, text, secondary=None, kind=Gtk.MessageType.INFO):
    d = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=kind,
                          buttons=Gtk.ButtonsType.OK, text=text)
    if secondary:
        d.format_secondary_text(secondary)
    d.run()
    d.destroy()


def error(parent, text, secondary=None):
    message(parent, text, secondary, Gtk.MessageType.ERROR)


def confirm(parent, text, secondary=None, ok_label="OK", destructive=False):
    d = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE, text=text)
    if secondary:
        d.format_secondary_text(secondary)
    d.add_button("Cancel", Gtk.ResponseType.CANCEL)
    b = d.add_button(ok_label, Gtk.ResponseType.OK)
    b.get_style_context().add_class("destructive-action" if destructive else "suggested-action")
    d.set_default_response(Gtk.ResponseType.OK)
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


def ask_save(parent, text, secondary="Your changes will be lost if you don't save them.",
             save_label="Save", discard_label="Don't Save"):
    """Returns 'save', 'discard' or 'cancel'."""
    d = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE, text=text)
    d.format_secondary_text(secondary)
    d.add_button(discard_label, 1)
    d.add_button("Cancel", Gtk.ResponseType.CANCEL)
    b = d.add_button(save_label, Gtk.ResponseType.OK)
    b.get_style_context().add_class("suggested-action")
    d.set_default_response(Gtk.ResponseType.OK)
    r = d.run()
    d.destroy()
    return {1: "discard", Gtk.ResponseType.OK: "save"}.get(r, "cancel")


def ask_changed_on_disk(parent, name):
    """Saving over a file another program changed. Returns 'merge',
    'overwrite' or 'cancel'."""
    d = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE,
                          text="“%s” was changed by another program" % name)
    d.format_secondary_text(
        "A sync tool or another KeePass app saved this file since Velkey opened it.\n\n"
        "Merge and Save keeps both: changes made elsewhere are combined with yours, and when the same "
        "entry was changed on both sides the newer version wins and the other is kept in its history.\n\n"
        "Overwrite replaces the file with your version and loses the changes made elsewhere.")
    d.add_button("Overwrite", 1).get_style_context().add_class("destructive-action")
    d.add_button("Cancel", Gtk.ResponseType.CANCEL)
    b = d.add_button("Merge and Save", Gtk.ResponseType.OK)
    b.get_style_context().add_class("suggested-action")
    d.set_default_response(Gtk.ResponseType.OK)
    r = d.run()
    d.destroy()
    return {1: "overwrite", Gtk.ResponseType.OK: "merge"}.get(r, "cancel")


def password_entry(text="", placeholder="", visible=False):
    e = Gtk.Entry()
    e.set_text(text or "")
    e.set_visibility(visible)
    e.set_placeholder_text(placeholder)
    e.set_input_purpose(Gtk.InputPurpose.PASSWORD)
    e.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY,
                              "view-conceal-symbolic" if visible else "view-reveal-symbolic")
    e.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Show / hide")

    def toggle(entry, pos, ev):
        v = not entry.get_visibility()
        entry.set_visibility(v)
        entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY,
                                      "view-conceal-symbolic" if v else "view-reveal-symbolic")
        if hasattr(entry, "_on_vis"):
            entry._on_vis(v)
    e.connect("icon-press", toggle)
    return e


def quality_bits(pw):
    """Strength estimate in bits (shared with the password health report)."""
    return health.estimate_bits(pw)


def quality_widget():
    box = Gtk.Box(spacing=10)
    bar = Gtk.LevelBar()
    bar.set_min_value(0)
    bar.set_max_value(128)
    bar.add_offset_value("low", 48)
    bar.add_offset_value("high", 80)
    bar.add_offset_value("full", 128)
    bar.set_hexpand(True)
    bar.set_valign(Gtk.Align.CENTER)
    lbl = Gtk.Label(label="0 bits")
    lbl.get_style_context().add_class("dim")
    lbl.set_width_chars(9)
    lbl.set_xalign(1)
    box.pack_start(bar, True, True, 0)
    box.pack_start(lbl, False, False, 0)

    def update(pw):
        b = quality_bits(pw)
        bar.set_value(min(b, 128))
        lbl.set_text("%d bits" % b)
    box.update = update
    return box


def key_label(text):
    l = Gtk.Label(label=text)
    l.set_xalign(1)
    l.get_style_context().add_class("key")
    return l


def text_view(text="", mono=False, height=120):
    tv = Gtk.TextView()
    tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    tv.get_buffer().set_text(text or "")
    tv.set_left_margin(4)
    tv.set_right_margin(4)
    if mono:
        tv.set_monospace(True)
    sw = Gtk.ScrolledWindow()
    sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    sw.set_min_content_height(height)
    sw.add(tv)
    sw.get_style_context().add_class("textframe")
    sw.get_style_context().add_class("plain")
    return sw, tv


def tv_text(tv):
    b = tv.get_buffer()
    return b.get_text(b.get_start_iter(), b.get_end_iter(), True)


def grid():
    g = Gtk.Grid()
    g.set_row_spacing(10)
    g.set_column_spacing(12)
    g.set_border_width(18)
    return g


def make_dialog(parent, title, ok_label="OK", width=560, height=-1):
    d = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    d.set_default_size(width, height)
    d.add_button("Cancel", Gtk.ResponseType.CANCEL)
    if ok_label:
        b = d.add_button(ok_label, Gtk.ResponseType.OK)
        b.get_style_context().add_class("suggested-action")
        b.set_can_default(True)
        d.set_default_response(Gtk.ResponseType.OK)
    return d


def simple_list(columns, height=160):
    """TreeView with text columns. Returns (scrolled, view, store)."""
    store = Gtk.ListStore(*([object] + [str] * len(columns)))
    view = Gtk.TreeView(model=store)
    for i, (title, expand) in enumerate(columns):
        r = Gtk.CellRendererText()
        r.set_property("ellipsize", Pango.EllipsizeMode.END)
        c = Gtk.TreeViewColumn(title, r, text=i + 1)
        c.set_expand(expand)
        c.set_resizable(True)
        view.append_column(c)
    sw = Gtk.ScrolledWindow()
    sw.set_min_content_height(height)
    sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    sw.set_shadow_type(Gtk.ShadowType.IN)
    sw.add(view)
    return sw, view, store


def selected_row(view):
    model, it = view.get_selection().get_selected()
    return (model, it) if it else (model, None)


def button_column(*buttons):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    for label, cb in buttons:
        b = Gtk.Button(label=label)
        b.connect("clicked", lambda _b, f=cb: f())
        box.pack_start(b, False, False, 0)
    return box


def fmt_dt(d):
    if d is None:
        return ""
    return d.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def parse_local_dt(text):
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            d = datetime.datetime.strptime(text, fmt)
            return d.astimezone(datetime.timezone.utc)
        except ValueError:
            continue
    return None
