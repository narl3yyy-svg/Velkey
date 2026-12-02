"""Copying to the clipboard (marked secret), clearing it, opening URLs."""
import os
import re
import shlex
import subprocess
import time

from gi.repository import GLib, Gdk, Gio, Gtk

from .. import autotype, dialogs, kdbx, otp


class ClipboardMixin:
    """Part of MainWindow (see window/__init__.py)."""

    # ========================================================== clipboard
    def copy(self, text, what="Value"):
        if not text:
            self.set_status("%s is empty" % what, 3)
            return
        self._clip_own(text)
        self._back_to_previous()
        timeout = int(self.config.get("clipboard_timeout"))
        if self._clip_timer:
            GLib.source_remove(self._clip_timer)
            self._clip_timer = None
        if timeout > 0:
            self._clip_deadline = time.time() + timeout
            self._clip_timer = GLib.timeout_add_seconds(timeout, self._clip_expire)
            self.set_status("%s copied to clipboard" % what, 4)
        else:
            self.set_status("%s copied to clipboard" % what, 4)

    def _back_to_previous(self):
        """After a copy from the main window, hand focus back to the window the
        user was working in (e.g. the browser), so Velkey falls behind it."""
        if not self.config.get("back_after_copy") or not self.is_active():
            return  # copied from a dialog, or Velkey is not in front anyway
        if self.app.probe.focus_previous(os.getpid()):
            return
        win = self.get_window()
        if win is not None and autotype.session_type() == "x11":
            win.lower()

    # The clipboard is offered with KDE's password-manager hint so clipboard
    # managers (Klipper, CopyQ…) do not keep the password in their history.
    # Velkey remembers whether it still owns the clipboard instead of reading
    # it back: on Wayland another app's clipboard cannot be read without focus.
    _CLIP_TARGETS = ("UTF8_STRING", "text/plain;charset=utf-8", "text/plain", "TEXT", "STRING", "COMPOUND_TEXT",
                     "x-kde-passwordManagerHint")

    def _autotype_clipboard(self, text):
        """Auto-Type pastes characters the keyboard layout has no key for:
        put them on the clipboard (marked secret), or blank it (text=None)."""
        self._clip_own("" if text is None else text)
        if text is None:
            self._clip_text = None

    def _clip_widget(self):
        w = getattr(self, "_clip_w", None)
        if w is None:
            w = self._clip_w = Gtk.Invisible()
            w.connect("selection-get", self._clip_get)
            w.connect("selection-clear-event", self._clip_lost)
        return w

    def _clip_own(self, text):
        sel = Gdk.SELECTION_CLIPBOARD
        self._clip_text = text
        if autotype.IS_MAC:  # macOS: GTK's own clipboard talks to the system pasteboard
            self._clip_owned = False
            Gtk.Clipboard.get(sel).set_text(text, -1)
            return
        w = self._clip_widget()
        # same order as GtkClipboard: take ownership first, then announce the
        # formats (the other way round, Wayland drops the very first copy)
        self._clip_owned = Gtk.selection_owner_set(w, sel, Gtk.get_current_event_time())
        if not self._clip_owned:  # fall back to plain GTK (no hint)
            Gtk.Clipboard.get(sel).set_text(text, -1)
            return
        Gtk.selection_clear_targets(w, sel)
        for i, t in enumerate(self._CLIP_TARGETS):
            Gtk.selection_add_target(w, sel, Gdk.Atom.intern(t, False), i)

    def _clip_get(self, w, data, info, _time):
        if self._CLIP_TARGETS[info] == "x-kde-passwordManagerHint":
            data.set(data.get_target(), 8, b"secret")
        else:
            data.set_text(self._clip_text or "", -1)  # blank once cleared

    def _clip_lost(self, *_):
        # something else was copied: it is not ours to clear any more
        self._clip_owned = False
        self._clip_text = None
        return False

    def _clip_expire(self):
        self._clip_timer = None
        self.clear_clipboard()
        return False

    def clear_clipboard(self):
        # always end the countdown, even when there is nothing left to clear
        # (something else was copied meanwhile, or Auto-Type used the clipboard)
        self._clip_deadline = 0
        self.status_right.set_text(self._hotkey_text())
        if self._clip_timer:
            GLib.source_remove(self._clip_timer)
            self._clip_timer = None
        if self._clip_text is None:
            return
        ours = self._clip_text
        self._clip_text = None
        if getattr(self, "_clip_owned", False):
            # Replace the password with blank text (still marked secret) instead of
            # emptying the clipboard: an empty clipboard makes Klipper put back the
            # newest item of its history, which would then be pasted.
            self._clip_own("")
            self._clip_text = None
        else:
            # fallback path (plain set_text): clear only if it still holds our text
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            if cb.wait_is_text_available() and cb.wait_for_text() == ours:
                cb.set_text("", -1)
                cb.clear()

    def _hotkey_text(self):
        hk = self.app.hotkey
        if hk is None:
            return ""
        if hk.backend == "external":
            return "Global Auto-Type: bind  velkey --auto-type"
        if hk.error:
            return "Auto-Type hot key: %s" % hk.error
        return "Global Auto-Type: %s" % hk.spec

    def _entry_arg(self, e):
        return e if isinstance(e, kdbx.Entry) else self.selected_entry()

    def copy_username(self, e=None):
        e = self._entry_arg(e)
        if e:
            self.copy(autotype.resolve_refs(self.db, e.username), "User name")
            e.touch(modify=False)

    def copy_password(self, e=None):
        e = self._entry_arg(e)
        if e:
            self.copy(autotype.resolve_refs(self.db, e.password), "Password")
            e.touch(modify=False)

    def copy_url(self, e=None):
        e = self._entry_arg(e)
        if e:
            self.copy(e.url, "URL")

    def copy_otp(self, e=None):
        e = self._entry_arg(e)
        if not e:
            return
        cfg = otp.from_entry(e)
        if cfg is None:
            self.set_status("This entry has no TOTP configured (Edit Entry → OTP)", 4)
            return
        left = cfg.remaining()
        if left <= 4:
            # the code expires before it can be pasted: copy the next one right away
            # (copying later, from a timer, could happen after you left Velkey)
            self.copy(cfg.code(time.time() + cfg.period), "TOTP code")
            self.set_status("Next TOTP code copied (the current one expires in %d s)" % left, 5)
            return
        self.copy(cfg.code(), "TOTP code")

    def open_url(self, e=None):
        e = self._entry_arg(e)
        if not e:
            return
        url = kdbx._text(e.el, "OverrideURL") or e.url
        if not url:
            return

        def sub(m):
            v = autotype.field_value(e, m.group(1).upper())
            return v if v is not None else m.group(0)
        url = re.sub(r"\{([^{}]+)\}", sub, url)
        try:
            if url.lower().startswith("cmd://"):
                subprocess.Popen(shlex.split(url[6:]), start_new_session=True)
            else:
                if "://" not in url and not url.startswith("mailto:"):
                    url = "https://" + url
                Gio.AppInfo.launch_default_for_uri(url, None)
            e.touch(modify=False)
        except Exception as ex:
            dialogs.error(self, "Could not open URL", str(ex))
