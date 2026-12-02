# GTK 4 / libadwaita migration plan

Status: **plan only.** Velkey stays on GTK 3 for now. This note records what a move would involve,
what actually blocks it, and a safe order of work. Numbers are from the code at the time of writing.

## What is *not* a blocker (despite appearances)

The integrations people usually expect to break are already independent of GTK:

| Feature | How Velkey does it today | GTK 4 impact |
|---|---|---|
| Tray icon | `tray.py`: StatusNotifierItem + `com.canonical.dbusmenu` over plain Gio D-Bus | None. GTK 4 dropped `Gtk.StatusIcon`, but Velkey never used it |
| Global hot key | KDE `kglobalaccel` (D-Bus), X11 `XGrabKey` (ctypes), GNOME custom keybinding (`gsettings`, `install.sh`), macOS Carbon `RegisterEventHotKey` (ctypes) | None |
| Auto-Type typing | RemoteDesktop portal (D-Bus), XTest (ctypes), macOS CGEvent (ctypes) | Only the key-map lookups change (below) |
| Field checks | AT-SPI (`a11y.py`) | None |
| Browser URL | session files (`browser.py`), AppleScript | None |

## What does block it

1. **Synchronous dialogs everywhere.** 38 calls to `Gtk.Dialog.run()` (plus `_run_busy`, which spins
   `Gtk.main_iteration_do`). GTK 4 removed both. Every "ask, then continue" flow (save over a changed
   file, unlock confirmations, import, merge, master key, Touch ID) must become callback- or
   async-based. This is most of the work and the riskiest part, because these flows guard
   destructive actions.
2. **Menus.** 17 uses of `Gtk.Menu` / `Gtk.MenuItem` / `Gtk.MenuBar` / `CheckMenuItem`, including the
   menu bar built by `_menu()` / `_fill_menu()` and the context menus. They must move to
   `Gio.Menu` + actions (`Gtk.PopoverMenuBar`, `Gtk.PopoverMenu`). Accelerators move to
   `Gtk.Application.set_accels_for_action`. On macOS this is an improvement (`set_menubar` gives
   the native global menu).
3. **Window state.** `window-state-event`, `iconify()` / `deiconify()` (7 uses), `configure-event`,
   `set_keep_above`, `set_type_hint` and `Gdk.Window.set_cursor` are gone. *Lock on minimize* and
   *Minimize to tray* depend on knowing about minimizing: on X11 and macOS this needs
   `Gdk.Toplevel` state (`notify::state`); on KDE Wayland Velkey already asks KWin. The Auto-Type
   picker's keep-above has no GTK 4 equivalent on Wayland.
4. **Lists.** The entry list and group tree are `Gtk.TreeView` with `ListStore` / `TreeStore`
   (17 uses), with custom sorting, drag and drop and column persistence. `TreeView` still exists in
   GTK 4 but is deprecated since 4.10; a real port means `Gtk.ColumnView` / `Gtk.ListView` with
   `Gio.ListStore`, rewriting selection, sort and DnD.
5. **Events and widgets.** `key-press-event` handlers (5) become `Gtk.EventControllerKey`;
   `pack_start` / `pack_end` (147) become `append`; `set_border_width` (9) becomes margins;
   `Gtk.Clipboard` (4) becomes async `Gdk.Clipboard`; `FileChooserDialog` (14) becomes
   `Gtk.FileDialog` (GTK 4.10+). `Gdk.Keymap` (used in `autotype/portal.py` and `autotype/hotkey.py` to map characters to keys)
   is gone; GTK 4 has `Gdk.Display.map_keyval`, which covers it.
6. **Platform availability.** Velkey promises Python 3.8+ on what distributions ship.
   `Gtk.FileDialog` needs GTK 4.10; libadwaita's `AdwAlertDialog` needs 1.5. Debian 12, Ubuntu
   22.04 and older LTS releases ship older versions. On macOS, Homebrew's GTK 4 works; the
   tray is not affected (the StatusNotifierItem tray is Linux-only today, in either toolkit).

## libadwaita: yes or no?

- **For:** modern GNOME look, adaptive layouts, `AdwAlertDialog`, built-in accent colours.
- **Against:** looks foreign on KDE (Velkey's largest Wayland audience for Auto-Type), restyles
  everything (our `theme.py` CSS would be dropped), and raises the minimum distribution further.

Recommendation: port to **plain GTK 4 first**, keep `theme.py`'s look, and decide on libadwaita
separately, possibly as an optional style on GNOME only.

## Suggested order (when the time comes)

1. ~~Split `window.py` / `dialogs.py` / `autotype.py`~~ (done: `velkey/window/`, `velkey/dialogs/`,
   `velkey/autotype/`), so each part can be ported and reviewed on its own.
2. Replace every `dialog.run()` with an async helper (`ask(parent, …, callback)`), **still on GTK 3**,
   one flow at a time, with tests for the decisions (save / merge / overwrite / cancel). This removes
   the biggest blocker without changing toolkits.
3. Move menus to `Gio.Menu` + actions, still on GTK 3 (`Gtk.Menu.new_from_model` exists there).
4. Isolate window-state handling (minimize, keep-above, cursor) behind a small module.
5. Switch `gi.require_version("Gtk", "4.0")`, then port widgets, lists and clipboard.
6. Re-test the platform matrix: KDE/GNOME × Wayland/X11, macOS; tray, hot key, Auto-Type, lock on
   minimize, Touch ID.

Steps 2–4 are useful on GTK 3 alone and make step 5 mostly mechanical.
