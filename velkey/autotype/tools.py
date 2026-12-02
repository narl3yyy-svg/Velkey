"""Wayland typing fallback through wtype / ydotool, if installed."""
import os
import shutil
import subprocess
import time

import gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk  # noqa: E402


class ToolTyper:
    """Fallback using wtype (wlroots) or ydotool if one of them is installed."""

    def __init__(self):
        self.tool = shutil.which("wtype") or shutil.which("ydotool")
        self.name = os.path.basename(self.tool) if self.tool else "none"

    def available(self):
        return self.tool is not None

    def prepare(self, cb):
        cb(True, None)

    def run(self, events):
        is_wtype = self.name == "wtype"
        for ev in events:
            if ev[0] == "sleep":
                time.sleep(ev[1])
                continue
            _, ks, mods = ev
            name = Gdk.keyval_name(ks) or ""
            uni = Gdk.keyval_to_unicode(ks)
            if is_wtype:
                args = [self.tool]
                for m in mods:
                    args += ["-M", {"super": "logo"}.get(m, m)]
                if uni and not mods and len(name) != 0 and name not in ("Return", "Tab", "BackSpace"):
                    args += [chr(uni)]
                else:
                    args += ["-k", name]
                for m in mods:
                    args += ["-m", {"super": "logo"}.get(m, m)]
            else:
                if uni and not mods:
                    args = [self.tool, "type", "--", chr(uni)]
                else:
                    continue
            subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
