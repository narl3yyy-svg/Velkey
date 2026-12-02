<div align="center">

<img src="icons/hicolor/256x256/apps/velkey.png" width="112" alt="Velkey logo">

# Velkey

**A fast, native password manager for Linux and macOS that opens your KeePass databases.**

Your existing `.kdbx` files · Global Auto-Type · TOTP codes · No account, no cloud

[![Version](https://img.shields.io/github/v/tag/narl3yyy-svg/Velkey?label=version&style=for-the-badge&color=6c8cff)](CHANGELOG.md)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS-1b1f26?style=for-the-badge&logo=linux&logoColor=white)](#-install)
[![KDBX](https://img.shields.io/badge/KDBX-3.1_%2F_4.x-6c8cff?style=for-the-badge)](#-security)
[![Wayland](https://img.shields.io/badge/Wayland%20%2B%20X11-ready-3ddc97?style=for-the-badge)](docs/auto-type.md)
[![License](https://img.shields.io/badge/license-GPL--3.0-8a92a3?style=for-the-badge)](LICENSE)

<img src="docs/screenshot.png" alt="Velkey main window" width="880">

[Install](#-install) · [Quick start](#-quick-start) · [User guide](docs/guide.md) · [Auto-Type](docs/auto-type.md) · [TOTP](docs/totp.md) · [FAQ](docs/faq.md) · [What's new](CHANGELOG.md)

</div>

---

## ✨ Why Velkey

Velkey reads and writes the same `.kdbx` files as **KeePass, KeePassXC, KeeWeb and the KeePass mobile apps**. Point it at the database you already have. You don't need to convert or import anything, and every other app can still open the file.

<table>
<tr>
<td width="50%" valign="top">

🔐 **Full KDBX 3.1 / 4.x**<br>
AES-256 or ChaCha20 · AES-KDF / Argon2d / Argon2id · password, key file, or both

⌨️ **Global Auto-Type**<br>
Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> on a login page and Velkey types your login, but only into the site it belongs to

⏱ **TOTP / 2FA**<br>
Live one-time codes in the list and details panel. <kbd>Ctrl</kbd>+<kbd>T</kbd> copies the code

</td>
<td width="50%" valign="top">

🌑 **Native & dark**<br>
GTK 3 with a clean dark theme and an adjustable accent color

🪶 **Lightweight**<br>
Pure Python on what your desktop already ships (GTK 3, OpenSSL). No Electron, no daemons

🛡 **Safe saves**<br>
Atomic writes, a `.bak` of the previous version, and changes made elsewhere (a sync tool, another KeePass app) merged in instead of lost

</td>
</tr>
</table>

Also included: entry history, attachments, custom fields and icons, recycle bin, tags, expiry dates, password generator, a password health report, drag & drop, smart filters, tray icon, auto-lock and clipboard auto-clear.

---

## 📦 Install

```bash
git clone https://github.com/narl3yyy-svg/Velkey.git
cd Velkey
```

**Try it without installing.** Run it straight from the folder:

```bash
./run.sh
```

**Install it** (for your user only, no root) once you're happy with it:

```bash
./install.sh
```

Velkey then appears in your app menu and `.kdbx` files open in it on double-click.

| Command | What it does |
|---|---|
| `./run.sh` | Run from the folder, nothing installed. Your taskbar still shows the Velkey icon |
| `./install.sh` | Install to `~/.local` with a menu entry and `.kdbx` file association |
| `./install.sh --autostart` | Also start minimized at login so global Auto-Type is always ready |
| `./install.sh --uninstall` | Remove Velkey. Your databases and settings stay untouched |

**Requirements:** Python 3.8+, GTK 3 with PyGObject, and OpenSSL 3.2+. These are preinstalled on Ubuntu 24.04+, Fedora, Arch and most KDE / GNOME desktops. If anything is missing, the installer offers to install it.

### 🍎 macOS (Apple silicon M1 or newer, Intel too)

You need [Homebrew](https://brew.sh). Then, in Terminal:

```bash
git clone https://github.com/narl3yyy-svg/Velkey.git
cd Velkey
./runmac.sh
```

`./installmac.sh` installs **Velkey.app** in `~/Applications`. Touch ID, Auto-Type permissions and what works on a Mac: [docs/macos.md](docs/macos.md).

---

## 🚀 Quick start

1. **Open** Velkey and click **Open Database…**, or **File → New Database** to start fresh.
2. **Unlock** it with your master password (and key file, if you use one), then press <kbd>Enter</kbd>.
3. **Find** an entry: pick a group on the left, or just start typing to search everything.
4. **Use** it:

| You want to… | Do this |
|---|---|
| Copy the user name / password | <kbd>Ctrl</kbd>+<kbd>B</kbd> / <kbd>Ctrl</kbd>+<kbd>C</kbd>, or double-click the cell |
| Copy the 2FA code | <kbd>Ctrl</kbd>+<kbd>T</kbd>, or double-click the OTP cell |
| Open the website | <kbd>Ctrl</kbd>+<kbd>U</kbd>, or double-click the URL |
| Log in automatically | Click into the site's login form, press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> |
| Add / edit an entry | <kbd>Ctrl</kbd>+<kbd>I</kbd> / <kbd>Enter</kbd> |
| Save | <kbd>Ctrl</kbd>+<kbd>S</kbd> |

Adding or editing an entry saves right away; deletions wait for <kbd>Ctrl</kbd>+<kbd>S</kbd> (and <kbd>Ctrl</kbd>+<kbd>Z</kbd> undoes them). If a sync tool or another KeePass app changed the file meanwhile, Velkey offers to **merge** both versions. Copied passwords are wiped from the clipboard after 12 seconds. More in the [user guide](docs/guide.md).

---

## 🔒 Security

- All encryption runs through your system's **OpenSSL**. There is no hand-rolled crypto for the heavy lifting.
- Your master password is never stored. Only the path of the last database and key file is remembered (`~/.config/velkey/config.json`).
- Databases are saved as **KDBX 4.1**. KDBX 3.1 files are upgraded on first save. KeePass 2.35+, KeePassXC and current mobile apps all read KDBX 4.
- **Not supported:** Twofish databases (a KeePass plugin cipher), KeePass 1.x `.kdb` files, KeePass plugins.
- Copied passwords are marked as secret, so clipboard managers like Klipper don't save them in their history. When the timer runs out, the clipboard is left blank (not refilled from the clipboard history).
- Found a security problem? Please report it privately. See [SECURITY.md](SECURITY.md).

---

## 📚 Documentation

| Page | What's in it |
|---|---|
| [User guide](docs/guide.md) | Saving and merging, several databases, moving entries, password health report, YubiKey, shortcuts, settings, command line |
| [Auto-Type](docs/auto-type.md) | How the global hot key finds the right entry and site, the password-box check |
| [Custom sequences](docs/auto-type-sequences.md) | `{USERNAME}{TAB}…` reference for two-step logins, 2FA and special keys |
| [Hot key setup](docs/hotkey-setup.md) | KDE, GNOME, other X11 desktops, Sway / Hyprland |
| [Two-factor codes](docs/totp.md) | Adding TOTP to an entry |
| [macOS](docs/macos.md) | Installing as a Mac app, Touch ID, Auto-Type permission |
| [FAQ](docs/faq.md) | Hot key does nothing, 2FA code rejected, using KeePassXC on the same file |
| [What's new](CHANGELOG.md) | Every release |

---

## 🛠 Development

```bash
python3 -m unittest discover -s tests -t .   # run the tests (no extra packages needed)
sh tools/install-hooks.sh                    # block pushes that contain personal data
```

The tests check the encryption against published test vectors (NIST, RFC 8439, RFC 9106, RFC 6238), round-trip real database files, and cover the Auto-Type safety rules. GitHub runs them on every push, together with a CodeQL security scan and a scan for personal data. Use demo data (`alex@example.com`, `example.com`) in tests, docs and screenshots.

---

<div align="center">

Free software under the [GNU GPL v3.0](LICENSE).<br>
<sub>Velkey is an independent project and is not affiliated with KeePass or Dominik Reichl.</sub>

</div>
