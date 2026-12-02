"""Custom field and Auto-Type window-rule sub-dialogs."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from .. import kdbx
from .common import grid, key_label, make_dialog, text_view, tv_text


# ---------------------------------------------------------------------------
# field / association sub-dialogs
# ---------------------------------------------------------------------------
def edit_field_dialog(parent, name="", value="", protected=False, existing=()):
    d = make_dialog(parent, "Edit String Field" if name else "Add String Field", width=460)
    g = grid()
    ne = Gtk.Entry()
    ne.set_text(name)
    ne.set_hexpand(True)
    g.attach(key_label("Name"), 0, 0, 1, 1)
    g.attach(ne, 1, 0, 1, 1)
    sw, tv = text_view(value, height=110)
    g.attach(key_label("Value"), 0, 1, 1, 1)
    g.attach(sw, 1, 1, 1, 1)
    pc = Gtk.CheckButton(label="Enable in-memory protection (hide value)")
    pc.set_active(protected)
    g.attach(pc, 1, 2, 1, 1)
    err = Gtk.Label(xalign=0)
    err.get_style_context().add_class("error")
    g.attach(err, 1, 3, 1, 1)
    d.get_content_area().add(g)
    d.show_all()
    while True:
        if d.run() != Gtk.ResponseType.OK:
            d.destroy()
            return None
        n = ne.get_text().strip()
        if not n:
            err.set_text("Please enter a name.")
            continue
        if n in kdbx.STANDARD_FIELDS:
            err.set_text("This name is reserved for a standard field.")
            continue
        if n != name and n in existing:
            err.set_text("A field with this name already exists.")
            continue
        res = (n, tv_text(tv), pc.get_active())
        d.destroy()
        return res


def edit_assoc_dialog(parent, window="", seq=""):
    d = make_dialog(parent, "Auto-Type Window Association", width=520)
    g = grid()
    we = Gtk.Entry()
    we.set_text(window)
    we.set_hexpand(True)
    we.set_placeholder_text("e.g.  *Firefox*   or   //regex//")
    g.attach(key_label("Target window"), 0, 0, 1, 1)
    g.attach(we, 1, 0, 1, 1)
    hint = Gtk.Label(label="A window title, or a page address (https://site.com/*). Wildcards * and ? work. Case-insensitive.", xalign=0)
    hint.get_style_context().add_class("dim")
    g.attach(hint, 1, 1, 1, 1)
    se = Gtk.Entry()
    se.set_text(seq)
    se.set_placeholder_text("leave empty to use the entry's default sequence")
    g.attach(key_label("Sequence"), 0, 2, 1, 1)
    g.attach(se, 1, 2, 1, 1)
    d.get_content_area().add(g)
    d.show_all()
    r = d.run()
    res = (we.get_text().strip(), se.get_text().strip()) if r == Gtk.ResponseType.OK else None
    d.destroy()
    if res and not res[0]:
        return None
    return res


PLACEHOLDER_HELP = ("{TITLE} {USERNAME} {PASSWORD} {URL} {NOTES} {TOTP} {S:Field}\n"
                    "{TAB} {ENTER} {SPACE} {BS} {DEL} {UP} {DOWN} {LEFT} {RIGHT} {HOME} {END} {ESC} {F1}…\n"
                    "{DELAY 500}  {DELAY=50}  {CLEARFIELD}   + Shift  ^ Ctrl  % Alt  ~ Enter")
