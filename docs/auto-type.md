# Auto-Type

Auto-Type types your login into a website or app for you. It's faster than copy & paste, and it never touches the clipboard.

## Global Auto-Type: <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd>

1. Open the login page and **click into the user name field**.
2. Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd>.
3. Velkey looks at the active window, finds the matching entry and types `user name → Tab → password → Enter`. If several entries match, you get a short list to pick from.

## Auto-Type the selected entry: toolbar ⌨ button or <kbd>Ctrl</kbd>+<kbd>V</kbd>

Velkey minimizes itself and types into the window you were in before. It types **only if that window belongs to the entry**. Otherwise it cancels and tells you why.

## How Velkey knows it's the right site

In a **browser**, Velkey reads the page's real **URL** from the browser's own session file, so it knows the actual site even when the window just says *"Example Mail - Helium"*. This works with Chrome, Chromium, Helium, Brave, Vivaldi, Edge, Opera, Firefox, LibreWolf and Zen (including Flatpak and Snap). Then an entry matches when:

- its **URL** is on the same site: an entry for `https://accounts.google.com` ↔ a tab on `mail.google.com`
  - "Same site" uses the [Public Suffix List](https://publicsuffix.org) that ships with Velkey, so pages people can create for themselves on a shared host are kept apart: an entry for `alice.github.io` never matches `evil.github.io` (the same goes for `vercel.app`, `myshopify.com`, `s3.amazonaws.com` and thousands more).
  - Want it stricter? *Tools → Options → Auto-Type → Strict address match* only accepts the entry's exact host or a page below it: an entry for `example.com` fits `login.example.com`, but an entry for `accounts.google.com` no longer fits `mail.google.com`.
- one of its **window rules** (Edit Entry → *Auto-Type* tab) fits. A rule that is a web address is checked against the page URL, e.g. `https://login.example.com/users/*` (KeePass's `??:URL:https://…` form works too)

When the URL is known, a page that only *looks* right (same title, different domain) is **not** matched. In other apps, or if the URL can't be found, Velkey falls back to the window title:

- its **title** or **URL domain** appears in the window title: an entry named *GitHub* ↔ *"Sign in to GitHub — Brave"*
- a window rule fits the title. Rules support `*` wildcards and `//regex//`

> [!NOTE]
> Browsers save their tab list about 2 seconds after a page loads. If you press the hot key the instant a page appears, Velkey waits a moment and checks again.

## Accented letters and symbols your keyboard doesn't have

On Wayland Velkey types with the keys of your keyboard layout. Characters your layout has no key for (`é`, `ß`, `¼` on a US keyboard) are **pasted** instead: Velkey puts just those on the clipboard (marked secret, so clipboard history ignores them), presses <kbd>Ctrl</kbd>+<kbd>V</kbd>, and blanks the clipboard again. Turn it off in *Tools → Options → Auto-Type* if you prefer.

## The password only goes into a password box

Velkey checks **which field the cursor is in** before it types your password:

| Where you clicked | What Velkey does |
|---|---|
| The **password box** | Types only the password (and Enter). The user name part is skipped |
| The **user name box** | Types the user name and Tab. It types the password **only if** the cursor then lands in a password box. Otherwise it stops and tells you |
On two-step logins (Google, Microsoft…), press the shortcut once on the user name page, click **Next**, then click the password box and press it again.

Velkey reads the field type through the Linux accessibility system (AT-SPI), the same thing screen readers use. This works automatically in **Firefox** and in regular desktop apps. **Chrome, Helium, Brave and other Chromium browsers** don't report their fields unless their accessibility is turned on, so there Velkey types the usual *user name → Tab → password*, like KeePass does. The site check above still applies, so nothing is ever typed into the wrong site. There's nothing to set up either way.

If nothing matches, **nothing is typed**. You can relax this in *Tools → Options → Auto-Type → "Only type into a window that matches the entry"*, but it's on by default for your safety.

See also: [custom sequences](auto-type-sequences.md) (two-step logins, 2FA, special keys) and [hot key setup per desktop](hotkey-setup.md).

---

[← Back to the README](../README.md)
