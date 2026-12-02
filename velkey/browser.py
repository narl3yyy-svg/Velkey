"""Find the URL of the page shown in a browser window.

Browsers on Linux do not put the URL in the window title, and Wayland gives
no way to read another app's address bar. Every mainstream browser however
keeps a live session file listing each tab's title and URL, so the window
title ("Example Mail - Helium") can be mapped back to the page URL.

  * Chromium family (Chrome, Chromium, Helium, Brave, Vivaldi, Edge, Opera…):
    <profile>/Sessions/Session_*   (SNSS command log, written ~2.5 s after a
    page loads)
  * Firefox family (Firefox, LibreWolf, Zen, Floorp…):
    <profile>/sessionstore-backups/recovery.jsonlz4   (written every ~15 s)

On macOS the same files live under ~/Library/Application Support; Safari
keeps none we can read, so its URL comes from AppleScript (see macos.py).

Only read locally, never stored or sent anywhere.
"""
import glob
import json
import os
import re
import struct
import time

from . import psl

HOME = os.path.expanduser("~")
MAX_AGE = 3 * 24 * 3600      # ignore session files of browsers not used lately
SEPARATORS = (" - ", " — ", " – ", " | ")

_CHROMIUM_GLOBS = [
    "~/.config/*/*/Sessions/Session_*",           # google-chrome/Default, net.imput.helium/Default
    "~/.config/*/*/*/Sessions/Session_*",         # BraveSoftware/Brave-Browser/Default
    "~/.var/app/*/config/*/*/Sessions/Session_*",  # Flatpak
    "~/.var/app/*/config/*/*/*/Sessions/Session_*",
    "~/snap/*/common/*/*/Sessions/Session_*",      # Snap chromium
    "~/snap/*/current/.config/*/*/Sessions/Session_*",
    "~/Library/Application Support/*/*/Sessions/Session_*",      # macOS: Google/Chrome/Default, net.imput.helium/Default
    "~/Library/Application Support/*/*/*/Sessions/Session_*",    # macOS: BraveSoftware/Brave-Browser/Default
]
_FIREFOX_GLOBS = [
    "~/.mozilla/firefox/*/sessionstore-backups/recovery.jsonlz4",
    "~/.librewolf/*/sessionstore-backups/recovery.jsonlz4",
    "~/.zen/*/sessionstore-backups/recovery.jsonlz4",
    "~/.floorp/*/sessionstore-backups/recovery.jsonlz4",
    "~/.var/app/*/.mozilla/firefox/*/sessionstore-backups/recovery.jsonlz4",
    "~/snap/firefox/common/.mozilla/firefox/*/sessionstore-backups/recovery.jsonlz4",
    "~/Library/Application Support/*/Profiles/*/sessionstore-backups/recovery.jsonlz4",  # macOS Firefox, Zen…
]

_cache = {}  # path -> (mtime, size, [(title, url), ...] oldest first)


# ------------------------------------------------------------------ parsers
def _chromium_tabs(data):
    """(title, url, active) of the page each open tab currently shows, from an
    SNSS log. `active` is True for the selected tab of each window."""
    if data[:4] != b"SNSS":
        return []
    navs = {}      # tab id -> {navigation index: (title, url)}
    selected = {}  # tab id -> current navigation index
    last = {}      # tab id -> navigation index updated last
    tab_window = {}  # tab id -> window id
    tab_index = {}   # tab id -> position in its window
    win_sel = {}     # window id -> position of the selected tab
    pos = 8
    n = len(data)
    while pos + 2 <= n:
        size = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        if size == 0 or pos + size > n:
            break
        cid = data[pos]
        body = data[pos + 1:pos + size]
        pos += size
        try:
            if cid == 7:  # kCommandSetSelectedNavigationIndex {tab, index}
                tab, idx = struct.unpack_from("<ii", body, 0)
                selected[tab] = idx
                continue
            if cid == 16:  # kCommandTabClosed {tab, time}
                tab = struct.unpack_from("<i", body, 0)[0]
                navs.pop(tab, None)
                tab_window.pop(tab, None)
                continue
            if cid == 0:  # kCommandSetTabWindow {window, tab}
                win, tab = struct.unpack_from("<ii", body, 0)
                tab_window[tab] = win
                continue
            if cid == 2:  # kCommandSetTabIndexInWindow {tab, index}
                tab, idx = struct.unpack_from("<ii", body, 0)
                tab_index[tab] = idx
                continue
            if cid == 8:  # kCommandSetSelectedTabInIndex {window, index}
                win, idx = struct.unpack_from("<ii", body, 0)
                win_sel[win] = idx
                continue
            if cid != 6:  # kCommandUpdateTabNavigation (pickled)
                continue
            tab, idx = struct.unpack_from("<ii", body, 4)
            p = 4 + 8  # pickle payload size, tab id, navigation index
            ln = struct.unpack_from("<i", body, p)[0]
            p += 4
            url = body[p:p + ln].decode("utf-8", "replace")
            p += (ln + 3) & ~3
            ln = struct.unpack_from("<i", body, p)[0]
            p += 4
            title = body[p:p + 2 * ln].decode("utf-16-le", "replace")
        except (struct.error, ValueError):
            continue
        navs.setdefault(tab, {})[idx] = (title, url)
        last[tab] = idx
    active = {t for t, w in tab_window.items() if w in win_sel and tab_index.get(t) == win_sel[w]}
    out = []
    for tab, entries in navs.items():
        cur = entries.get(selected.get(tab, last.get(tab)))
        if cur and cur[1].startswith(("http://", "https://")):
            out.append((cur[0], cur[1], tab in active))
    return out


class SessionFileError(ValueError):
    """A browser session file is damaged or not what it claims to be."""


MAX_SESSION_BYTES = 64 * 1024 * 1024  # a real recovery.jsonlz4 is a few MB at most


def _lz4_block(src, max_out=MAX_SESSION_BYTES):
    """Decode one raw LZ4 block. Raises SessionFileError on malformed or
    oversized input (never IndexError, never unbounded memory)."""
    dst = bytearray()
    i, n = 0, len(src)

    def length(base):
        nonlocal i
        if base != 15:
            return base
        while True:
            if i >= n:
                raise SessionFileError("truncated LZ4 length")
            b = src[i]
            i += 1
            base += b
            if base > max_out:
                raise SessionFileError("LZ4 length too large")
            if b != 255:
                return base

    while i < n:
        tok = src[i]
        i += 1
        lit = length(tok >> 4)
        if i + lit > n or len(dst) + lit > max_out:
            raise SessionFileError("LZ4 literal runs past the end")
        dst += src[i:i + lit]
        i += lit
        if i >= n:
            break
        if i + 2 > n:
            raise SessionFileError("truncated LZ4 match offset")
        off = src[i] | (src[i + 1] << 8)
        i += 2
        ml = length(tok & 15) + 4
        if off == 0 or off > len(dst):
            raise SessionFileError("LZ4 match offset outside the output")
        if len(dst) + ml > max_out:
            raise SessionFileError("LZ4 output too large")
        start = len(dst) - off
        if off >= ml:
            dst += dst[start:start + ml]
        else:
            for k in range(ml):
                dst.append(dst[start + k])
    return bytes(dst)


def _int(v, default):
    try:
        return int(v)
    except (TypeError, ValueError, OverflowError):
        return default


def _firefox_tabs(data):
    """(title, url, active) per tab from recovery.jsonlz4; [] if damaged."""
    if data[:8] != b"mozLz40\0" or len(data) < 12:
        return []
    want = struct.unpack_from("<I", data, 8)[0]
    try:
        js = json.loads(_lz4_block(data[12:], min(MAX_SESSION_BYTES, max(want, 0))))
    except (SessionFileError, ValueError, RecursionError):
        return []
    out = []
    windows = js.get("windows") if isinstance(js, dict) else None
    for w in windows if isinstance(windows, list) else []:
        if not isinstance(w, dict):
            continue
        sel = _int(w.get("selected"), 0) - 1
        tabs = w.get("tabs")
        for n, t in enumerate(tabs if isinstance(tabs, list) else []):
            if not isinstance(t, dict):
                continue
            entries = t.get("entries")
            if not isinstance(entries, list):
                continue
            idx = _int(t.get("index") or len(entries), 0) - 1
            if 0 <= idx < len(entries) and isinstance(entries[idx], dict):
                e = entries[idx]
                url, title = e.get("url"), e.get("title")
                if isinstance(url, str) and url.startswith(("http://", "https://")):
                    out.append((title if isinstance(title, str) else "", url, n == sel))
    return out


def _tabs(path, parser):
    try:
        st = os.stat(path)
    except OSError:
        return []
    c = _cache.get(path)
    if c and c[0] == st.st_mtime and c[1] == st.st_size:
        return c[2]
    try:
        with open(path, "rb") as f:
            tabs = parser(f.read())
    except Exception:
        tabs = []
    _cache[path] = (st.st_mtime, st.st_size, tabs)
    return tabs


# ------------------------------------------------------------------- lookup
BROWSERS = ("helium", "chrome", "chromium", "brave", "vivaldi", "edge", "opera", "yandex", "thorium",
            "cromite", "ungoogled", "firefox", "librewolf", "zen", "floorp", "waterfox", "mullvad", "tor browser",
            "iceweasel", "icecat")


def _page_titles(window_title):
    """'Example Mail - Helium' -> ['Example Mail - Helium', 'Example Mail']. Only a trailing browser
    name is removed, so 'Login - Evil Site - Helium' never becomes 'Login'."""
    t = (window_title or "").strip()
    out = [t] if t else []
    cut = max((t.rfind(s) for s in SEPARATORS), default=-1)
    if cut > 0 and any(b in t[cut:].lower() for b in BROWSERS):
        out.append(t[:cut].strip())
    return out


def site(url):
    """Registrable domain (eTLD+1, by the Public Suffix List):
    https://accounts.google.com/x -> google.com, https://alice.github.io ->
    alice.github.io. IP addresses and single-label hosts are returned whole."""
    return psl.registrable_domain(psl.hostname(url))


def _bare(host):
    return host[4:] if host.startswith("www.") and host.count(".") >= 2 else host


def same_site(entry_url, page_url, strict=False):
    """True if an entry saved for `entry_url` may be typed into `page_url`.

    Default: both are on the same registrable domain (accounts.google.com and
    mail.google.com; never alice.github.io and evil.github.io).
    strict: the entry's host must be the page's host or a parent of it
    (example.com fits login.example.com, login.example.com does not fit
    www.example.com); a leading "www." is ignored."""
    eh, ph = psl.hostname(entry_url), psl.hostname(page_url)
    if not eh or not ph:
        return False
    es, ps = site(entry_url), site(page_url)
    if es != ps:
        return False
    if not strict:
        return True
    eh, ph = _bare(eh), _bare(ph)
    return ph == eh or ph.endswith("." + eh)


def _session_files():
    now = time.time()
    files = []
    for pattern, parser in [(g, _chromium_tabs) for g in _CHROMIUM_GLOBS] + \
                           [(g, _firefox_tabs) for g in _FIREFOX_GLOBS]:
        for p in glob.glob(os.path.expanduser(pattern)):
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            if now - m < MAX_AGE:
                files.append((m, p, parser))
    files.sort(reverse=True)  # most recently written (= the browser in use) first
    return files


def _title_names_site(page_title, url):
    """True if a word of the page title is part of the site's name:
    'Login - Example Bank' and https://login.examplebank.com/..."""
    name = psl.site_label(psl.hostname(url))
    if not name:
        return False
    words = re.findall(r"[a-z0-9]{3,}", page_title.lower())
    return any(w in name for w in words if len(w) >= 4 or w == name)


def url_for_window(window_title):
    """URL of the page whose title matches the browser window title, or ''."""
    candidates = _page_titles(window_title)
    if not candidates:
        return ""
    files = _session_files()  # browser used most recently first
    for cand in candidates:
        for _m, path, parser in files:
            hits = [url for title, url, _a in _tabs(path, parser) if title == cand]
            if hits:
                # two open tabs with this title on different sites: refuse to guess
                return hits[-1] if len({site(u) for u in hits}) == 1 else ""
    # Chromium does not always save the title of a page (e.g. a tab opened by
    # a link, or a title set by script). Fall back to the selected tab of each
    # window, accepted only when it has no saved title and the window title
    # names its site.
    page = candidates[-1]
    for _m, path, parser in files:
        hits = [url for title, url, active in _tabs(path, parser)
                if active and not title and _title_names_site(page, url)]
        if hits:
            return hits[-1] if len({site(u) for u in hits}) == 1 else ""
    return ""
