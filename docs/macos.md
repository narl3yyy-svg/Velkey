# Velkey on macOS

Apple silicon (M1 or newer) and Intel Macs.

## Install

You need [Homebrew](https://brew.sh). Then, in Terminal:

```bash
git clone https://github.com/narl3yyy-svg/Velkey.git
cd Velkey
./runmac.sh
```

The first time, `runmac.sh` lists the Homebrew packages Velkey needs (GTK 3, PyGObject, OpenSSL 3, icons) and installs them after you say yes. `./run.sh` does the same on a Mac.

**Install it as a Mac app** once you're happy with it:

```bash
./installmac.sh
```

This creates **Velkey.app** in your own Applications folder (`~/Applications`, no admin password). Open it from Spotlight, Launchpad or Finder and keep it in the Dock like any other app. `.kdbx` files open in it via right-click → **Open With → Velkey**. The app has its own copy of Velkey, so you can delete the downloaded folder afterwards.

| Command | What it does |
|---|---|
| `./runmac.sh` | Run from the folder, nothing installed |
| `./installmac.sh` | Install or update `~/Applications/Velkey.app` |
| `./installmac.sh --uninstall` | Remove the app. Your databases and settings stay untouched |

| Works on macOS | Linux-only for now |
|---|---|
| Open, create and edit databases, tabs, search, groups | Tray icon |
| TOTP codes, copy with ⌘C / ⌘B / ⌘T, clipboard auto-clear | Lock when the screen locks |
| **Touch ID** to unlock | |
| **Auto-Type** and the global hot key <kbd>Control</kbd>+<kbd>Option</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> | |
| Export / import entries, password generator, all settings | |

**Auto-Type on macOS** needs one permission: the first time, macOS asks you to allow Velkey under **System Settings → Privacy & Security → Accessibility** (when you run `./runmac.sh`, allow **Terminal** instead). Velkey reads the page address from Chrome, Brave, Edge, Helium, Vivaldi and Firefox like on Linux; for **Safari** macOS asks once whether Velkey may read Safari's address. The password-box check works in apps that report their fields (Safari and native apps); elsewhere Velkey types user name → Tab → password like KeePass.

**Touch ID:** after you unlock a database with its password, Velkey offers to remember it in your Mac's Keychain; from then on the unlock screen asks for your fingerprint. You can also turn it on any time with *File → Set Up Touch ID for This Database…*, which says exactly why if it can't (no sensor, no fingerprint enrolled…). Typing the password always works too, and *File → Forget Touch ID for This Database* turns it off. `./runmac.sh --check-touchid` checks it from Terminal. (Needs Apple's command-line tools, which Homebrew already installs.)

Something not working? `./runmac.sh --check-autotype` checks each step (permission, active window, page address, hot key) and says what's missing.

Shortcuts work with ⌘ as well as Ctrl. Velkey uses GTK, so it looks the same as on Linux rather than like a native Mac app.

---

[← Back to the README](../README.md)
