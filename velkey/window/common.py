"""Constants and the per-tab document shared by the main window parts."""


APP_NAME = "Velkey"
MASK = "••••••••"
TARGET_ENTRY = "VELKEY_ENTRY"
TARGET_GROUP = "VELKEY_GROUP"

# entry list store columns
C_OBJ, C_TITLE, C_USER, C_PASS, C_URL, C_NOTES, C_ICON, C_FG, C_BG, C_STRIKE, C_MOD, C_GROUP = range(12)


class _Doc:
    """One database tab: its file, and the database once unlocked."""

    def __init__(self, path=None):
        self.path = path
        self.db = None
        self.keyfile = None
        self.group_uuid = None   # view state, restored when switching back
        self.filter = None
        self.search = ""
        self.pending = []        # unsaved deletions (kdbx.ChangeLog), newest last
        self.dirty = False       # other unsaved changes
        self.page = None
        self.label = None
        self.icon = None
