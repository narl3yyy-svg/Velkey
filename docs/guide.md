# Using Velkey

- [Saving](#saving)
- [Changed by another program? Merge](#changed-by-another-program-merge)
- [Several databases at once](#several-databases-at-once)
- [Password health report](#password-health-report)
- [YubiKey unlock (experimental)](#yubikey-unlock-experimental)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Settings](#settings)
- [Command line](#command-line)

## Saving

| You… | Saved? |
|---|---|
| **Add** an entry and press **OK** | Yes, right away |
| **Edit** an entry and press **OK** | Yes, right away (**Cancel** saves nothing) |
| **Delete** an entry, group or custom icon | **No.** The tab shows `*`. <kbd>Ctrl</kbd>+<kbd>Z</kbd> brings it back, <kbd>Ctrl</kbd>+<kbd>S</kbd> saves the deletion. Closing or locking asks you first. |

Deleting by accident never reaches the file on its own: automatic saves after adding or editing write everything **except** pending deletions. You can change this in *Tools → Options → Files*.

After you copy something, Velkey **steps back**: the window you were using (e.g. your browser) comes to the front, so you can paste right away. On KDE it picks the window on the same monitor; turn it off in *Tools → Options → Security*.

## Changed by another program? Merge

If a sync tool (Syncthing, Nextcloud, Dropbox…) or another KeePass app saved the file while Velkey had it open, <kbd>Ctrl</kbd>+<kbd>S</kbd> asks what to do:

- **Merge and Save** (the default) combines both versions, the way KeePassXC does: new entries and groups from both sides are kept; when the same entry was changed on both sides, the **newer** change wins and the other one goes into the entry's **history**; moves and deletions are carried over unless the item was changed again afterwards. Your master key and database settings stay as they are.
- **Overwrite** replaces the file with your version. Changes made elsewhere are lost.
- **Cancel** saves nothing.

Automatic saves never overwrite such a file: Velkey tells you and waits for <kbd>Ctrl</kbd>+<kbd>S</kbd>. To merge any other copy of a database (e.g. a "conflicted copy" from Dropbox), use **File → Merge From Database…**; the result is saved with the next save.

Anything you copy is **wiped from the clipboard after 12 seconds** (change it in *Tools → Options*). Velkey remembers the databases you had open and the group and entry you were on in each, but never your passwords.

## Several databases at once

Open another database (<kbd>Ctrl</kbd>+<kbd>O</kbd>) and it gets **its own tab**. The databases you already have open stay open.

- Switch tabs with a click, <kbd>Ctrl</kbd>+<kbd>Tab</kbd>, or <kbd>Ctrl</kbd>+<kbd>Page Down</kbd> / <kbd>Page Up</kbd>. Drag a tab to reorder it.
- **Close** one with its **×** or <kbd>Ctrl</kbd>+<kbd>W</kbd>. **Lock** (<kbd>Ctrl</kbd>+<kbd>L</kbd>) locks all of them.
- Global Auto-Type looks in **every unlocked tab**.
- Next time you start Velkey, the same tabs come back (locked).

### Move an entry to another database

| Both databases on this computer | Taking it to another computer or person |
|---|---|
| Open both, go to the tab with the entry, right-click it → **Copy to Database** → pick the other database | Highlight one or more entries (<kbd>Ctrl</kbd>/<kbd>Shift</kbd>+click, or <kbd>Ctrl</kbd>+<kbd>A</kbd>), right-click → **Export Selected Entries…** Velkey saves them in one small **encrypted** `.kdbx` file with a password you choose |
| | In the other database: right-click → **Import Entries…** (also in the *Entry* and *File* menus), pick that file and type its password. The entries land in the selected group |

If the other database **already has** some of the entries (same title, user name, password and URL, or the same entry with an older or newer password), Velkey lists them and lets you **skip the duplicates**, import anyway, or cancel.

Copies keep everything: password, 2FA code, attachments, icon, Auto-Type rules and history. The original stays where it was. To move it instead, delete the original after copying. The exported file is a normal KeePass database, so KeePass and KeePassXC can open it too.

## Password health report

*Tools → Password Health Report…* lists the passwords worth fixing:

| Problem | Meaning |
|---|---|
| **No password** | The entry has an empty password |
| **Expired** / **Expires soon** | Its expiry date has passed, or is within 7 days |
| **Reused** | Another entry has exactly the same password |
| **Weak** | Rough strength below 64 bits: short, a common word like `Password1!`, or a pattern like `abc123` / `qwerty` |
| **Old** | The password hasn't changed in 12 months (change it at the top of the report; 0 turns it off). Velkey looks at the entry's history, so editing only the notes doesn't count as a change |

Click a column to sort, double-click a row to jump to the entry. **Exclude from Report** hides an entry you know about (the same flag as KeePassXC's *Exclude from database reports*, so both apps respect it).

Everything is checked on your computer and the report is **never saved**. To find reused passwords Velkey compares fingerprints of them in memory, never copies of the passwords. *Find → Weak Passwords* and *Find → Old Passwords* show the same entries in the main list.

## YubiKey unlock (experimental)

A database can also require a **YubiKey**, on top of the master password or key file. Velkey does this the same way as KeePassXC (HMAC-SHA1 challenge-response), so a database protected like this in KeePassXC opens in Velkey and the other way round.

- **What you need:** a YubiKey with a slot set up for *HMAC-SHA1 challenge-response* (e.g. `ykman otp chalresp --generate 2`), and Yubico's `ykchalresp` (package *yubikey-personalization*) or `ykman` (*yubikey-manager*) installed. Without one of those tools the option doesn't appear.
- **Open:** pick *YubiKey slot 1* or *2* under **Hardware key** on the unlock screen, then unlock and touch the key if it blinks. Velkey remembers the slot for that file.
- **Turn it on or off:** *File → Change Master Key…*, or choose it when creating a new database. Velkey tries the key once before it uses it, so a slot that isn't set up can't lock you out.
- **Keep a backup key.** Without the YubiKey the database can't be opened. Program a second YubiKey with the same secret.

> [!WARNING]
> This is **experimental**. It follows KeePassXC's published source and is tested against a software stand-in for the YubiKey, but it hasn't yet been checked with a real YubiKey on both apps. Keep a copy of your database without the hardware key until you have opened the protected one in KeePassXC as well. OnlyKey and other keys aren't supported yet.

## Keyboard shortcuts

| Shortcut | Action | | Shortcut | Action |
|---|---|---|---|---|
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> | Global Auto-Type | | <kbd>Ctrl</kbd>+<kbd>I</kbd> | Add entry |
| <kbd>Ctrl</kbd>+<kbd>V</kbd> | Auto-Type selected entry | | <kbd>Enter</kbd> | Edit entry |
| <kbd>Ctrl</kbd>+<kbd>B</kbd> | Copy user name | | <kbd>Ctrl</kbd>+<kbd>K</kbd> | Duplicate entry |
| <kbd>Ctrl</kbd>+<kbd>C</kbd> | Copy password | | <kbd>Delete</kbd> | Delete entry |
| <kbd>Ctrl</kbd>+<kbd>T</kbd> | Copy TOTP code | | <kbd>F2</kbd> | Edit group |
| <kbd>Ctrl</kbd>+<kbd>U</kbd> | Open URL | | <kbd>Ctrl</kbd>+<kbd>F</kbd> | Search |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>U</kbd> | Copy URL | | <kbd>Ctrl</kbd>+<kbd>G</kbd> | Password generator |
| <kbd>Ctrl</kbd>+<kbd>S</kbd> | Save | | <kbd>Ctrl</kbd>+<kbd>L</kbd> | Lock workspace |
| <kbd>Ctrl</kbd>+<kbd>O</kbd> / <kbd>Ctrl</kbd>+<kbd>N</kbd> | Open / new database (new tab) | | <kbd>Ctrl</kbd>+<kbd>Q</kbd> | Quit |
| <kbd>Ctrl</kbd>+<kbd>Tab</kbd> | Next database tab | | <kbd>Ctrl</kbd>+<kbd>W</kbd> | Close database tab |

## Settings

**Tools → Options**

- **Security:** clipboard clear time, lock after inactivity, lock with the screen or on minimize
- **Interface:** tray icon, minimize / close to tray, start minimized, hide passwords or user names, OTP column, accent color
- **Auto-Type:** hot key (click and press a new combo), typing speed, URL matching, strict window matching, always show the picker
- **Files:** reopen last database, keep `.bak` backups, auto-save

**File → Database Settings** covers name, encryption, key derivation, recycle bin and history limits. **File → Change Master Key** changes your password or key file.

## Command line

```text
velkey [FILE.kdbx]     open Velkey (optionally with a database)
velkey --auto-type     trigger global Auto-Type in the running instance
velkey --lock          lock the running instance
velkey --minimized     start minimized (to the tray if available)
velkey --version
```

(Use `./run.sh` in place of `velkey` when running from the folder.)

---

[← Back to the README](../README.md)
