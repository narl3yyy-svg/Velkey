"""Password health report: weak, reused, old, expired and empty passwords.

Pure, offline, no GTK. The findings exist only in memory while the report is
shown: nothing here is written to disk. Reuse is found by comparing SHA-256
hashes of the passwords, salted per report, so the report never holds a
second copy of any password.

Entries KeePassXC users marked "exclude from database reports" (CustomData
KnownBad = true) are skipped, and the same flag can be set from Velkey.
"""
import datetime as _dt
import hashlib
import math
import os
import string
import xml.etree.ElementTree as ET

from .kdbx import _sub, _text, now_utc

WEAK_BITS = 64          # same as Find → Weak Passwords
EXPIRING_DAYS = 7       # same as Find → Entries Expiring in 7 Days
DEFAULT_MAX_AGE_MONTHS = 12

EMPTY, WEAK, REUSED, OLD, EXPIRED, EXPIRING = "empty", "weak", "reused", "old", "expired", "expiring"
LABELS = {EMPTY: "No password", WEAK: "Weak", REUSED: "Reused", OLD: "Old",
          EXPIRED: "Expired", EXPIRING: "Expires soon"}
SEVERITY = {EMPTY: 0, EXPIRED: 1, REUSED: 2, WEAK: 3, EXPIRING: 4, OLD: 5}  # lower = worse

# A few of the passwords and words attackers try first. Not a dictionary:
# just enough that "Password1!" is not rated as strong.
_COMMON = {
    "password", "passw0rd", "letmein", "welcome", "admin", "qwerty", "azerty", "qwertz", "dragon", "monkey",
    "master", "login", "princess", "sunshine", "football", "baseball", "iloveyou", "trustno1", "secret",
    "shadow", "superman", "batman", "starwars", "whatever", "freedom", "hello", "abc", "test", "guest",
    "changeme", "default", "summer", "winter", "spring", "autumn", "michael", "charlie", "jordan", "hunter",
}
_ROWS = ("abcdefghijklmnopqrstuvwxyz", "0123456789", "qwertyuiop", "asdfghjkl", "zxcvbnm", "azertyuiop",
         "qwertzuiop")


def _pool_bits(pw):
    pool = 0
    if any(c.islower() for c in pw):
        pool += 26
    if any(c.isupper() for c in pw):
        pool += 26
    if any(c.isdigit() for c in pw):
        pool += 10
    if any(c in string.punctuation for c in pw):
        pool += 32
    if " " in pw:
        pool += 1
    if any(ord(c) > 127 for c in pw):
        pool += 100
    pool = max(pool, 2)
    uniq = len(set(pw))
    eff_len = min(len(pw), uniq * 2 + (len(pw) - uniq) * 0.25)
    return eff_len * math.log2(pool)


def _pattern_chars(pw):
    """How many characters belong to runs (aaa), sequences (abc, 321) or
    keyboard rows (qwer), case-insensitively."""
    low = pw.lower()
    hit = [False] * len(low)
    for i in range(len(low) - 2):
        a, b, c = low[i:i + 3]
        run = a == b == c
        seq = any(a + b + c in row or c + b + a in row for row in _ROWS)
        if run or seq:
            hit[i] = hit[i + 1] = hit[i + 2] = True
    return sum(hit)


def estimate_bits(pw):
    """Rough strength in bits. The character-pool estimate, lowered for
    repeated characters, sequences, keyboard rows and very common words."""
    if not pw:
        return 0
    bits = _pool_bits(pw)
    n = len(pw)
    patterned = _pattern_chars(pw)
    if patterned:
        bits *= 1 - 0.75 * patterned / n
    low = pw.lower()
    core = low.strip(string.digits + string.punctuation + " ")
    for leet, plain in (("0", "o"), ("1", "i"), ("3", "e"), ("4", "a"), ("5", "s"), ("@", "a"), ("$", "s")):
        core = core.replace(leet, plain)
    if core in _COMMON or low in _COMMON:
        bits = min(bits, 10 + 3 * (n - len(core)))
    elif pw.isdigit():
        bits = min(bits, n * math.log2(10))
    return int(bits)


# ------------------------------------------------------------------ entries
def excluded(entry):
    """KeePassXC's 'exclude from database reports' flag."""
    cd = entry.el.find("CustomData")
    if cd is None:
        return False
    for it in cd.findall("Item"):
        if _text(it, "Key") == "KnownBad":
            return _text(it, "Value").strip().lower() == "true"
    return False


def set_excluded(entry, value=True):
    """Set or clear the KnownBad flag (KeePassXC-compatible). Marks the
    database modified; this flag is the only thing the report ever changes."""
    cd = entry.el.find("CustomData")
    if cd is None:
        if not value:
            return
        cd = ET.Element("CustomData")
        # KeePass keeps CustomData after the other entry fields, before History
        hist = entry.el.find("History")
        entry.el.insert(list(entry.el).index(hist) if hist is not None else len(entry.el), cd)
    for it in list(cd.findall("Item")):
        if _text(it, "Key") == "KnownBad":
            cd.remove(it)
    if value:
        it = _sub(cd, "Item")
        _sub(it, "Key", "KnownBad")
        _sub(it, "Value", "true")
    elif not len(cd):
        entry.el.remove(cd)
    entry.db.modified = True


def password_set_time(entry):
    """When the current password was set, as far as history tells: the
    oldest version in the newest run of versions with the same password.
    The real date can only be earlier, so 'old' is never reported falsely."""
    pw = entry.password
    when = entry.modified
    for h in reversed(entry.history()):
        if h.password != pw:
            break
        if h.modified is not None:
            when = h.modified
    return when


def _months_ago(now, months):
    y, m = divmod(now.month - 1 - months, 12)
    year, month = now.year + y, m + 1
    for day in (now.day, 30, 29, 28):
        try:
            return now.replace(year=year, month=month, day=day)
        except ValueError:
            continue


class Finding:
    __slots__ = ("entry", "kind", "detail")

    def __init__(self, entry, kind, detail=""):
        self.entry, self.kind, self.detail = entry, kind, detail

    @property
    def label(self):
        return LABELS[self.kind]

    @property
    def severity(self):
        return SEVERITY[self.kind]

    def __repr__(self):
        return "Finding(%r, %s, %r)" % (self.entry.title, self.kind, self.detail)


def check(db, max_age_months=DEFAULT_MAX_AGE_MONTHS, now=None, include_excluded=False):
    """All findings for the live entries of `db` (recycle bin left out),
    worst first. max_age_months=0 turns the 'old' check off."""
    now = now or now_utc()
    entries = [e for e in db.all_entries() if include_excluded or not excluded(e)]
    out = []
    salt = os.urandom(16)
    groups = {}
    for e in entries:
        pw = e.password
        if pw:
            groups.setdefault(hashlib.sha256(salt + pw.encode("utf-8")).digest(), []).append(e)
    reuse = {}
    for same in groups.values():
        if len(same) > 1:
            for e in same:
                reuse[e] = len(same) - 1
    old_before = _months_ago(now, max_age_months) if max_age_months else None
    soon = now + _dt.timedelta(days=EXPIRING_DAYS)
    for e in entries:
        pw = e.password
        if not pw:
            out.append(Finding(e, EMPTY))
        else:
            bits = estimate_bits(pw)
            if bits < WEAK_BITS:
                out.append(Finding(e, WEAK, "about %d bits" % bits))
            if e in reuse:
                n = reuse[e]
                out.append(Finding(e, REUSED, "same as %d other %s" % (n, "entry" if n == 1 else "entries")))
            if old_before is not None:
                set_at = password_set_time(e)
                if set_at is not None and set_at < old_before:
                    out.append(Finding(e, OLD, "unchanged since %s" % set_at.astimezone().strftime("%Y-%m-%d")))
        if e.expires and e.expiry_time is not None:
            if e.expiry_time <= now:
                out.append(Finding(e, EXPIRED, "on %s" % e.expiry_time.astimezone().strftime("%Y-%m-%d")))
            elif e.expiry_time <= soon:
                out.append(Finding(e, EXPIRING, "on %s" % e.expiry_time.astimezone().strftime("%Y-%m-%d")))
    out.sort(key=lambda f: (f.severity, f.entry.title.lower()))
    return out


def summary(findings):
    counts = {}
    for f in findings:
        counts[f.kind] = counts.get(f.kind, 0) + 1
    if not counts:
        return "No problems found."
    parts = ["%d %s" % (counts[k], LABELS[k].lower()) for k in sorted(counts, key=SEVERITY.get)]
    return ", ".join(parts)
