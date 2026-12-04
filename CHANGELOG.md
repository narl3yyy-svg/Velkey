# Changelog

Velkey uses [semantic versioning](https://semver.org): `MAJOR.MINOR.PATCH`.
While the major number is 0, Velkey is young and things may still change between minor versions.

The version is set in one place, [`velkey/__init__.py`](velkey/__init__.py). To release a new one: change it there, add a section here, commit, then tag it (e.g. `git tag -a v0.3.0 -m "Velkey 0.3.0"` and `git push origin v0.3.0`).

## [0.2.2] – 2026-12-03

### Fixed
- Clicking the tray icon now brings Velkey to the front on KDE Plasma (Wayland), instead of only highlighting it in the taskbar. Velkey now accepts the permission the panel sends with the click. Clicking again while Velkey is in front still hides it.
- KDE Plasma (Wayland): *Minimize to tray instead of taskbar* (and *Lock on minimize*) often did nothing, and minimizing left Velkey in the taskbar. Velkey's KWin helper script, which reports minimizing, did not always start: KWin can give a new script the same number as one that is already running, and Velkey's "run" request then reached the other script. A helper left over from a Velkey that did not shut down cleanly also kept the new one from loading. Velkey now replaces the leftover and has KWin start the script directly. The same fix applies to the short KWin scripts Auto-Type uses on KDE.

## [0.2.1] – 2026-12-02

### Fixed
- Memory leak: every right-click menu (on an entry, a group, or *Copy to Database*) stayed in memory for as long as Velkey ran, together with the entries it was opened on. Menus are now freed when they close.
- Replaced parts of the details pane, the recent-files list and the icon picker are now freed completely, instead of possibly keeping the entry they showed in memory.

### Changed
- Locking (and closing a database tab) now frees the decrypted database from memory straight away and hands unused memory back to the system, instead of waiting for Python's next clean-up.

## [0.2.0] – 2026-12-01

### Added
- **Merge.** When a sync tool or another KeePass app changed the database file while Velkey had it open, saving now offers **Merge and Save** (the default), **Overwrite** or **Cancel**. Merging works like KeePassXC: entries and groups are matched by their ID, the newer change wins and the other version is kept in the entry's history, moves and deletions carry over, and attachments and custom icons come along. New *File → Merge From Database…* merges any other copy of the database.
- **Password health report** (*Tools → Password Health Report…*): a sortable list of entries with no password, a weak, reused or old password, or an expired / soon-expiring date. Checked offline and never saved. *Exclude from Report* uses KeePassXC's flag, so both apps agree. New *Find → Old Passwords*.
- **YubiKey unlock (experimental).** A database can require a YubiKey (HMAC-SHA1 challenge-response, compatible with KeePassXC) in addition to its password or key file: choose the slot on the unlock screen, when creating a database or in *File → Change Master Key…*. Needs Yubico's `ykchalresp` or `ykman`; the option is hidden without them. Not yet verified with a real YubiKey.
- *Tools → Options → Auto-Type → Strict address match* (off by default): only type into a page on the entry's exact host or below it.

### Changed
- The password strength meter (and *Find → Weak Passwords*) now also notices very common words (`Password1!`, `P@ssw0rd`), runs like `aaaa` and sequences like `abc123` or `qwerty`, which it used to rate too high.

### Security
- Auto-Type could type a password saved for one site into another person's site on the same shared host, e.g. an entry for `alice.github.io` into a page on `evil.github.io` (also `vercel.app`, `myshopify.com`, `s3.amazonaws.com` and similar). Velkey now decides what counts as "the same site" with the Public Suffix List, which ships with Velkey (nothing is downloaded). Matching by window title uses the same rules.
- A damaged or deliberately crafted database file could ask for absurd key-derivation settings (many gigabytes of memory, or hours of work) and freeze the computer before the password was even checked. Velkey now asks first ("This database asks for an unusually expensive unlock") when a file wants more than 4 GB of memory, more than 64 parallel lanes or an extremely long unlock, and refuses impossible values outright. Normal databases are not affected.
- KeePass 2.x (KDBX 3.1) files: Velkey now checks the header checksum stored inside the database and refuses a file whose header was changed, as KeePass does.
- Damaged files with truncated or oversized length fields now give a clear "file is damaged" message instead of an internal error.
- Integrity checks of the database file now compare checksums in constant time.
- Damaged Firefox session files can no longer make Velkey's page-URL lookup use unlimited memory; damaged Chrome and Firefox session files are simply ignored.
- The settings file (`~/.config/velkey/config.json`, which lists your database and key-file paths) is now readable only by you, and an existing `~/.config/velkey` folder that others could read is tightened to owner-only.
- Saving a database now also flushes the folder entry to disk, so a power cut right after saving cannot bring back the old file.

### Deprecated
- Settings saved by the app before it was renamed Velkey are now copied to `~/.config/velkey/config.json` the first time Velkey starts. A later release will stop looking for the old settings file; start this version once before upgrading past it.

### Documentation
- The README is now short: what Velkey is, install, quick start, security and links. Everything else moved, unchanged, into [`docs/`](docs/): a [user guide](docs/guide.md), [Auto-Type](docs/auto-type.md), [custom sequences](docs/auto-type-sequences.md), [hot key setup](docs/hotkey-setup.md), [two-factor codes](docs/totp.md), [macOS](docs/macos.md) and the [FAQ](docs/faq.md).
- [`docs/gtk4-migration.md`](docs/gtk4-migration.md): what a future move to GTK 4 involves.

### Internal
- The three largest source files are split into packages, with no change in behaviour: `velkey/window/` (one part of the main window per module), `velkey/dialogs/` (one dialog per module) and `velkey/autotype/`, whose security-critical matching code now imports and is tested without GTK.
- Fuzz tests for the file parsers (KeePass headers, browser session files), run on every change.

## [0.1.10] – 2026-11-28

### Fixed
- KDE Plasma on Wayland: *Minimize to tray instead of taskbar* left Velkey in the taskbar, and *Lock on minimize* did not lock. GTK is never told about minimizing on Wayland, so Velkey now asks KWin to report it.

## [0.1.9] – 2026-11-28

### Fixed
- Closing Velkey asked "Save changes?" after you had only copied a user name or password, used Auto-Type or opened a URL. Using an entry is no longer counted as a change; its "last used" time is still recorded and written with the next real save.

## [0.1.8] – 2026-11-28

### Fixed
- The status bar could keep showing "Clipboard clears in 1s" after the timer ran out, when something else had been copied (or Auto-Type had used the clipboard) during the countdown.

## [0.1.7] – 2026-11-27

### Fixed
- macOS Touch ID could silently not appear (no sensor, no fingerprint enrolled, helper not built, or the one-time offer answered with "not now"). New *File → Set Up Touch ID for This Database…* works any time and otherwise says exactly why Touch ID can't be used; `./runmac.sh --check-touchid` checks it from Terminal, and `runmac.sh` / `installmac.sh` now show why the helper could not be built.

## [0.1.6] – 2026-11-27

### Added
- **Touch ID unlock on macOS.** After you unlock a database with its password, Velkey offers once to remember it: the password goes into this Mac's Keychain and the unlock screen then asks for your fingerprint (typing the password always works too). *File → Forget Touch ID for This Database* turns it off. Needs Apple's command-line tools, which Homebrew already installs; `runmac.sh` / `installmac.sh` build the small helper.

### Fixed
- Auto-Type no longer crashes on a system without a desktop message bus (D-Bus); it reports that typing is not available instead. This also made the GitHub test run fail since 0.1.3.
- macOS (and any synced folder): new and edited entries were sometimes not saved automatically. iCloud Drive and other sync tools touch the database file's timestamp, which Velkey took for "changed by another program" and silently skipped the save. Velkey now compares the file's contents; if another program really changed it, you get a clear notification instead.

## [0.1.5] – 2026-11-27

### Changed
- The password generator opened from an entry only shows an **example** of what your settings make. *Use Password* puts a new password with the same settings into the entry without ever showing it (the entry's eye button reveals it). The copy button is gone there. *Tools → Password Generator* still shows and copies the real password.

## [0.1.4] – 2026-11-27

### Fixed
- Auto-Type on Linux Wayland (KDE) dropped characters your keyboard layout has no key for, such as `é`, `ß`, `¼` or `¤` on a US layout. Velkey now pastes just those characters: it puts them on the clipboard (marked secret, so clipboard history ignores them), presses Ctrl+V and blanks the clipboard again. Everything else is still typed as keys. Can be turned off in *Tools → Options → Auto-Type*.

## [0.1.3] – 2026-11-27

### Fixed
- Auto-Type on Linux Wayland (KDE) left out `$` from passwords. Some keyboard layouts also map `$`, `(`, `)` and `<` to special extra keys, which Velkey picked and many apps (browsers among them) ignore. Characters are now always typed on the normal keys, e.g. `$` as Shift+4.

## [0.1.2] – 2026-11-27

### Fixed
- Using the global Auto-Type hot key while an Edit Entry (or other Velkey) dialog was open showed an entry picker that could not be clicked, typed into or closed, so Velkey seemed frozen. The picker now works and closes normally. Linux and macOS.

## [0.1.1] – 2026-11-27

### Fixed
- Reopening a database now scrolls the entry list back to exactly where you left it (same rows on screen, same entry selected). Before, it came back a row or two off. Linux and macOS.

## [0.1.0] – 2026-11-27

First numbered release.

### Databases
- Reads and writes KeePass KDBX 3.1 / 4.x (AES-256 or ChaCha20, AES-KDF / Argon2d / Argon2id), password and/or key file.
- Several databases open at once in tabs. The open tabs come back (locked) on the next start.
- Remembers the group and entry you were on in each database, even if you closed without saving.
- Saves automatically when you add or edit an entry. Deleting an entry, group or custom icon waits for <kbd>Ctrl</kbd>+<kbd>S</kbd>, and <kbd>Ctrl</kbd>+<kbd>Z</kbd> undoes it.
- Export selected entries to a password-protected `.kdbx`, and import them into another database (warns about duplicates). Copy entries between open databases.
- Custom icons: add, delete, remove unused; dark icons get a light tile so they stay visible.

### Auto-Type
- Global hot key <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> on KDE, GNOME, X11 and macOS.
- Only types into the window or site that matches the entry: real page URL from browser session files (Chrome-family, Firefox) or Safari, window rules (`https://…` or `??:URL:`), never just a look-alike title.
- The password only goes into a password box where the app reports its fields.

### Everyday use
- TOTP codes, copied with <kbd>Ctrl</kbd>+<kbd>T</kbd>.
- The clipboard is wiped after 12 s and kept out of clipboard-manager history.
- After copying, the window you were using comes back to the front.
- Double-click: URL opens in the browser; user name / password / OTP are copied; title or notes edit the entry.

### Platforms
- Linux: `./run.sh` or `./install.sh`.
- macOS (Apple silicon and Intel): `./runmac.sh` or `./installmac.sh` (installs `Velkey.app`).

[0.1.10]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.10
[0.1.9]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.9
[0.1.8]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.8
[0.1.7]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.7
[0.1.6]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.6
[0.1.5]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.5
[0.1.4]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.4
[0.1.3]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.3
[0.1.2]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.2
[0.1.1]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.1
[0.1.0]: https://github.com/narl3yyy-svg/Velkey/releases/tag/v0.1.0
