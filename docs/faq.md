# FAQ

## The hot key does nothing

- Velkey must be **running** (it can be minimized or in the tray).
- The database must be **unlocked**. If it's locked, Velkey pops up and asks for your password first.
- The window must **match an entry** (see [How Velkey knows it's the right site](auto-type.md#how-velkey-knows-its-the-right-site)). If none matches, you get a notification that nothing was typed.
- On KDE, check that nothing else uses the shortcut: *System Settings → Shortcuts → Velkey*.

## Can I get the password-box check in Chrome / Helium / Brave too?

Yes, optionally. Those browsers only report their fields when started with `--force-renderer-accessibility` (add it to the end of the `Exec=` line in the browser's `.desktop` file), or for one session via `chrome://accessibility` → *Native accessibility API support*. To see what Velkey sees, run `VELKEY_DEBUG=1 ./run.sh` and click a password box. A line like `[velkey a11y] focus … role=password text` should appear.

## The website says my 2FA code is wrong

- Make sure you pasted the **setup key** in the OTP tab, not a 6-digit code.
- Check that your computer clock is correct (`timedatectl` should show *System clock synchronized: yes*).
- Some sites use 8 digits or SHA-256. Paste the full `otpauth://` link, which carries those settings.

## Can I keep using KeePass / KeePassXC on the same file?

Yes. Velkey keeps everything in the standard format, including TOTP, history and attachments. If the file changes on disk while Velkey has it open (e.g. from Syncthing or Nextcloud), saving offers to **merge** both versions (see [Changed by another program? Merge](guide.md#changed-by-another-program-merge)).

---

[← Back to the README](../README.md)
