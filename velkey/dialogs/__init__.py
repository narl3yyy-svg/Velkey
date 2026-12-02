"""Dialogs, one per module: entry and group editors, password generator,
icon picker, master key, database settings, options, Auto-Type entry
selection and the password health report. Shared helpers live in `common`.

Every name stays reachable as `dialogs.<name>`.
"""
from .common import (  # noqa: F401
    ask_changed_on_disk,
    ask_save,
    button_column,
    confirm,
    error,
    fmt_dt,
    grid,
    key_label,
    make_dialog,
    message,
    parse_local_dt,
    password_entry,
    quality_bits,
    quality_widget,
    selected_row,
    simple_list,
    text_view,
    tv_text,
)
from .generator import (  # noqa: F401
    CHARSETS,
    GeneratorDialog,
    LOOKALIKE,
    generate_password,
)
from .icons import (  # noqa: F401
    IconPicker,
    icon_button,
)
from .fields import (  # noqa: F401
    PLACEHOLDER_HELP,
    edit_assoc_dialog,
    edit_field_dialog,
)
from .entry import (  # noqa: F401
    EntryDialog,
    push_history,
    snapshot,
)
from .group import (  # noqa: F401
    GroupDialog,
)
from .masterkey import (  # noqa: F401
    MasterKeyDialog,
    ask_key,
    ask_master_password,
    hwkey_combo,
    hwkey_slot,
)
from .dbsettings import (  # noqa: F401
    DatabaseSettingsDialog,
)
from .options import (  # noqa: F401
    HotkeyButton,
    OptionsDialog,
)
from .picker import (  # noqa: F401
    AutoTypePicker,
)
from .healthreport import (  # noqa: F401
    HealthDialog,
)
