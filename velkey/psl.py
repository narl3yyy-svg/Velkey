"""Public Suffix List lookups (stdlib only, no network).

The list is vendored in velkey/data/public_suffix_list.dat, including its
PRIVATE section, so github.io, vercel.app, myshopify.com, s3.amazonaws.com and
the like count as suffixes: alice.github.io and evil.github.io are different
sites. Maintainers refresh the file with tools/update_psl.py before a release.

Rules follow https://publicsuffix.org/list/ : normal rules, wildcards
("*.ck") and exceptions ("!www.ck"); a host no rule covers uses the implicit
"*" rule (its last label is the suffix).
"""
import ipaddress
import os
import threading
import urllib.parse

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "public_suffix_list.dat")

_lock = threading.Lock()
_rules = None  # (normal, wildcard, exception) sets of dotted, lower-case names


def _ascii(name):
    """'公司.cn' -> 'xn--55qx5d.cn'; unchanged when it cannot be encoded."""
    try:
        return ".".join(lab.encode("idna").decode("ascii") if lab and not lab.isascii() else lab
                        for lab in name.split("."))
    except UnicodeError:
        return name


def _load():
    global _rules
    with _lock:
        if _rules is not None:
            return _rules
        normal, wild, exc = set(), set(), set()
        try:
            with open(PATH, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            lines = []
        for line in lines:
            line = line.strip().lower()
            if not line or line.startswith("//"):
                continue
            for form in {line, _ascii(line)}:
                if form.startswith("!"):
                    exc.add(form[1:])
                elif form.startswith("*."):
                    wild.add(form[2:])
                else:
                    normal.add(form)
        _rules = (normal, wild, exc)
        return _rules


def loaded():
    """True if the vendored list could be read (it always ships with Velkey)."""
    return bool(_load()[0])


def hostname(url):
    """Lower-case host of a URL (or of a bare 'host/path'), without port,
    user info or trailing dot. '' when there is none."""
    u = (url or "").strip()
    if "://" not in u:
        u = "http://" + u
    try:
        host = urllib.parse.urlsplit(u).hostname or ""
    except ValueError:
        return ""
    return host.strip(".").lower()


def is_ip(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def public_suffix(host):
    """'www.foo.co.uk' -> 'co.uk', 'alice.github.io' -> 'github.io'."""
    labels = host.split(".")
    normal, wild, exc = _load()
    for i in range(len(labels)):
        name = ".".join(labels[i:])
        if name in exc:
            return ".".join(labels[i + 1:])
        if name in normal or (i + 1 < len(labels) and ".".join(labels[i + 1:]) in wild):
            return name
    return labels[-1]


def registrable_domain(host):
    """eTLD+1: 'accounts.google.com' -> 'google.com', 'alice.github.io' ->
    'alice.github.io'. IP addresses, single-label hosts ('localhost') and
    hosts that are themselves a public suffix are returned whole."""
    host = (host or "").strip(".").lower()
    if not host or is_ip(host) or "." not in host:
        return host
    suffix = public_suffix(host)
    if host == suffix:
        return host
    rest = host[:-len(suffix) - 1]
    return rest.rsplit(".", 1)[-1] + "." + suffix


def site_label(host):
    """The name part of a host's registrable domain: 'login.examplebank.co.uk'
    -> 'examplebank', 'alice.github.io' -> 'alice'. '' for IPs and suffixes."""
    host = (host or "").strip(".").lower()
    if not host or is_ip(host):
        return ""
    reg = registrable_domain(host)
    if "." not in reg or reg == public_suffix(reg):
        return reg if "." not in reg else ""
    return reg.split(".", 1)[0]
