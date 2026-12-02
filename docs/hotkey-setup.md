# Global hot key setup per desktop

The default hot key is <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> (<kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> on macOS).

| Desktop | Setup |
|---|---|
| **KDE Plasma** (Wayland & X11) | Automatic. Change it in *Tools → Options → Auto-Type* or *System Settings → Shortcuts → Velkey* |
| **GNOME** | Added by `install.sh` as a custom keyboard shortcut |
| **Other X11 desktops** | Grabbed directly by Velkey |
| **Sway, Hyprland, …** | Bind `velkey --auto-type` in your compositor config |

On **Wayland**, the first Auto-Type asks once for permission to send keyboard input. Choose **Allow** (and *Remember* if offered). Global Auto-Type works while Velkey is running, so use `--autostart` or *close to tray* to keep it ready.

---

[← Back to the README](../README.md)
