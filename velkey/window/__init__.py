"""Main window: KeePass-style layout (menu, toolbar, group tree, entry list,
entry details, status bar) with an embedded unlock screen.

MainWindow is assembled from mixins, one module per area; each holds its
methods unchanged. Shared constants and the per-tab _Doc are in `common`.
"""
import time

from gi.repository import GLib, Gtk

from .tabs import TabsMixin
from .ui import UiMixin
from .unlock import UnlockMixin
from .files import FilesMixin
from .lock import LockMixin
from .groups import GroupsMixin
from .entries import EntriesMixin
from .details import DetailsMixin
from .clipboard import ClipboardMixin
from .autotyping import AutoTypeMixin
from .edit import EditMixin
from .tools import ToolsMixin
from .keyboard import KeyboardMixin
from .common import (  # noqa: F401  (re-exported)
    APP_NAME,
    C_BG,
    C_FG,
    C_GROUP,
    C_ICON,
    C_MOD,
    C_NOTES,
    C_OBJ,
    C_PASS,
    C_STRIKE,
    C_TITLE,
    C_URL,
    C_USER,
    MASK,
    TARGET_ENTRY,
    TARGET_GROUP,
    _Doc,
)


class MainWindow(TabsMixin,
                 UiMixin,
                 UnlockMixin,
                 FilesMixin,
                 LockMixin,
                 GroupsMixin,
                 EntriesMixin,
                 DetailsMixin,
                 ClipboardMixin,
                 AutoTypeMixin,
                 EditMixin,
                 ToolsMixin,
                 KeyboardMixin,
                 Gtk.ApplicationWindow):
    # the current tab's database; all other code works on these
    db = property(lambda s: s.doc.db, lambda s, v: setattr(s.doc, "db", v))
    db_path = property(lambda s: s.doc.path, lambda s, v: setattr(s.doc, "path", v))
    keyfile = property(lambda s: s.doc.keyfile, lambda s, v: setattr(s.doc, "keyfile", v))

    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.app = app
        self.config = app.config
        app.typer.clipboard = self._autotype_clipboard  # for characters Auto-Type must paste
        self._docs = {}  # notebook page -> _Doc
        self.doc = _Doc()
        self.current_group = None
        self.filter_mode = None      # None | ("search", terms) | ("special", name)
        self._clip_text = None
        self._clip_timer = None
        self._clip_deadline = 0
        self._status_timer = None
        self._last_activity = time.time()
        self._pending_autotype = None
        self._backed_up = set()
        self._otp_cache = {}
        self._drag_items = None
        self._details_otp = None
        self._suspend_group_sel = False
        self.action_widgets = []      # (widget, condition)
        self.set_icon_name("velkey")
        w, h = self.config.get("window")
        self.set_default_size(w, h)
        if self.config.get("maximized"):
            self.maximize()

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.pack_start(self._build_menubar(), False, False, 0)
        self.toolbar = self._build_toolbar()
        root.pack_start(self.toolbar, False, False, 0)
        self.tabs = Gtk.Notebook()
        self.tabs.set_scrollable(True)
        self.tabs.set_show_border(False)
        self.tabs.get_style_context().add_class("db-tabs")
        self.tabs.connect("switch-page", self._on_switch_tab)
        self.tabs.connect("page-reordered", lambda *_: None)
        root.pack_start(self.tabs, False, False, 0)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.add_named(self._build_unlock_page(), "unlock")
        self.stack.add_named(self._build_db_page(), "db")
        root.pack_start(self.stack, True, True, 0)
        root.pack_start(self._build_statusbar(), False, False, 0)
        self.add(root)

        self.connect("key-press-event", self._on_key)
        self.connect("notify::is-active", lambda *_: self._touchid_auto())
        self.connect("delete-event", self._on_delete)
        self.connect("window-state-event", self._on_state)
        self.connect("event", self._on_any_event)
        self.connect("configure-event", self._on_configure)
        GLib.timeout_add(1000, self._tick)
        GLib.timeout_add_seconds(10, self._idle_check)
        self.show_all()
        self.toolbar.set_visible(self.config.get("show_toolbar"))
        self.details_box.set_visible(self.config.get("show_details"))
        self._apply_column_visibility()
        self._add_tab(self.doc)
        self._restore_tabs()
