"""Which entry belongs to the active window or page. Security-critical; pure,
no GTK (tested without a display)."""
import fnmatch
import re
import urllib.parse

from .. import browser, psl


# --------------------------------------------------------------------------
# window matching
# --------------------------------------------------------------------------
def _wild(pattern, title):
    p = pattern.strip()
    if len(p) > 2 and p.startswith("//") and p.endswith("//"):
        try:
            return re.search(p[2:-2], title, re.I) is not None
        except re.error:
            return False
    return fnmatch.fnmatchcase(title.lower(), p.lower())


def _domain_hit(text, title_lower):
    """An entry titled 'google.com' (or with URL accounts.google.com) matches a
    browser window titled 'Google - Mozilla Firefox': compare the name part of
    the registrable domain (Public Suffix List) as a whole word. For
    alice.github.io that is 'alice', never 'github'."""
    if " " in text or "." not in text:
        return False
    label = psl.site_label(psl.hostname(text))
    if len(label) < 3:
        return False
    return re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(label), title_lower) is not None


def _assoc_hit(pattern, title, url):
    p = (pattern or "").strip()
    if p[:7].upper() == "??:URL:":  # KeePass syntax: match the browser's URL
        return bool(url) and _wild(p[7:], url)
    if p[:8].lower() == "https://" or p[:7].lower() == "http://":  # a plain URL is a URL rule too
        return bool(url) and _wild(p, url)
    return bool(title) and _wild(p, title)


def match_sequence(e, window_title, match_url=True, url="", strict_host=False):
    """The sequence to type if entry `e` belongs to the window titled
    `window_title`, else None. `url` is the page URL when the window is a
    browser and it could be found (see browser.py). `strict_host`: the entry's
    host must be the page's host or a parent of it (see browser.same_site)."""
    title = window_title or ""
    if not title and not url:
        return None
    tl = title.lower()
    for w, s in e.associations():
        if w and _assoc_hit(w, title, url):
            return s or e.effective_sequence()
    if url and e.url and "://" in url:
        # the real URL is known: the entry's site must match it, a look-alike
        # page title is not enough (protects against phishing pages)
        return e.effective_sequence() if browser.same_site(e.url, url, strict_host) else None
    t = e.title.strip().lower()
    if t and (t in tl or _domain_hit(t, tl)):
        return e.effective_sequence()
    if match_url and e.url:
        host = urllib.parse.urlparse(e.url if "://" in e.url else "http://" + e.url).hostname
        if host and (host.lower().removeprefix("www.") in tl or _domain_hit(host.lower(), tl)):
            return e.effective_sequence()
    return None


def find_matches(db, window_title, match_url=True, url="", strict_host=False):
    res = []
    if not window_title and not url:
        return res
    for e in db.all_entries():
        if not e.autotype_enabled:
            continue
        g = e.parent
        if g is not None and not g.effective("autotype_enabled"):
            continue
        seq = match_sequence(e, window_title, match_url, url, strict_host)
        if seq is not None:
            res.append((e, seq))
    return res
