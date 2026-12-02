"""KeePass Auto-Type sequences: {PLACEHOLDERS}, field references and
parsing into actions. Pure, no GTK."""
import datetime
import re
import urllib.parse

from .. import otp


DEFAULT_SEQUENCE = "{USERNAME}{TAB}{PASSWORD}{ENTER}"

SPECIAL_KEYS = {
    "TAB": "Tab", "ENTER": "Return", "SPACE": "space", "BS": "BackSpace", "BKSP": "BackSpace",
    "BACKSPACE": "BackSpace", "DEL": "Delete", "DELETE": "Delete", "INS": "Insert", "INSERT": "Insert",
    "HOME": "Home", "END": "End", "PGUP": "Prior", "PGDN": "Next", "UP": "Up", "DOWN": "Down",
    "LEFT": "Left", "RIGHT": "Right", "ESC": "Escape", "WIN": "Super_L", "LWIN": "Super_L",
    "RWIN": "Super_R", "APPS": "Menu", "CAPSLOCK": "Caps_Lock", "NUMLOCK": "Num_Lock",
    "SCROLLLOCK": "Scroll_Lock", "PRTSC": "Print", "BREAK": "Break", "HELP": "Help",
    "ADD": "KP_Add", "SUBTRACT": "KP_Subtract", "MULTIPLY": "KP_Multiply", "DIVIDE": "KP_Divide",
}
for _i in range(10):
    SPECIAL_KEYS["NUMPAD%d" % _i] = "KP_%d" % _i
for _i in range(1, 25):
    SPECIAL_KEYS["F%d" % _i] = "F%d" % _i
LITERALS = set("+^%~(){}[]")
MOD_CHARS = {"+": "shift", "^": "ctrl", "%": "alt", "@": "super"}


# --------------------------------------------------------------------------
# placeholders / field references
# --------------------------------------------------------------------------
_REF_RE = re.compile(r"\{REF:([TUPAN])@([TUPANI]):([^}]*)\}", re.I)
_FIELD_CODES = {"T": "Title", "U": "UserName", "P": "Password", "A": "URL", "N": "Notes"}


def resolve_refs(db, text, depth=0):
    """Resolve KeePass {REF:X@Y:value} field references."""
    if not text or "{REF:" not in text.upper() or depth > 10:
        return text

    def repl(m):
        want, where, val = m.group(1).upper(), m.group(2).upper(), m.group(3)
        for e in db.all_entries(include_recycle=True):
            if where == "I":
                import base64
                try:
                    if base64.b64decode(e.uuid).hex().upper() != val.upper():
                        continue
                except Exception:
                    continue
            elif val.lower() not in e.get(_FIELD_CODES[where]).lower():
                continue
            if want == "I":
                import base64
                return base64.b64decode(e.uuid).hex().upper()
            return resolve_refs(db, e.get(_FIELD_CODES[want]), depth + 1)
        return m.group(0)
    return _REF_RE.sub(repl, text)


def field_value(entry, name):
    """Value for a placeholder name (already upper-cased), or None."""
    db = entry.db
    std = {"TITLE": "Title", "USERNAME": "UserName", "PASSWORD": "Password", "URL": "URL", "NOTES": "Notes"}
    if name in std:
        return resolve_refs(db, entry.get(std[name]))
    if name.startswith("S:"):
        key = name[2:]
        for k, v, _p in entry.fields():
            if k.upper() == key:
                return resolve_refs(db, v)
        return ""
    if name in ("TOTP", "TIMEOTP"):
        return otp.current_code(entry)
    if name == "GROUP":
        p = entry.parent
        return p.name if p else ""
    if name == "GROUP_PATH":
        p = entry.parent
        return p.path() if p else ""
    if name == "UUID":
        import base64
        return base64.b64decode(entry.uuid).hex().upper()
    if name.startswith("URL:"):
        u = urllib.parse.urlparse(entry.url)
        part = name[4:]
        return {"RMVSCM": entry.url.split("://", 1)[-1], "SCM": u.scheme, "HOST": u.hostname or "",
                "PORT": str(u.port or ""), "PATH": u.path, "QUERY": u.query,
                "USERINFO": u.username or ""}.get(part)
    now = datetime.datetime.now()
    dt = {"DT_SIMPLE": now.strftime("%Y%m%d%H%M%S"), "DT_YEAR": now.strftime("%Y"),
          "DT_MONTH": now.strftime("%m"), "DT_DAY": now.strftime("%d"), "DT_HOUR": now.strftime("%H"),
          "DT_MINUTE": now.strftime("%M"), "DT_SECOND": now.strftime("%S")}
    if name in dt:
        return dt[name]
    return None


def parse_sequence(seq, entry):
    """Parse a KeePass auto-type sequence into a list of actions:
    ('text', str) | ('key', keysym_name, mods) | ('char', ch, mods) |
    ('delay', ms) | ('setdelay', ms) | ('clearfield',)"""
    out = []
    mods = set()
    i = 0
    n = len(seq)
    while i < n:
        c = seq[i]
        if c in MOD_CHARS:
            mods.add(MOD_CHARS[c])
            i += 1
            continue
        if c == "~":
            out.append(("key", "Return", frozenset(mods)))
            mods = set()
            i += 1
            continue
        if c == "(" and mods:
            j = seq.find(")", i)
            if j < 0:
                j = n
            for ch in seq[i + 1:j]:
                out.append(("char", ch, frozenset(mods)))
            mods = set()
            i = j + 1
            continue
        if c == "{":
            # literal braces: {{} and {}}
            if seq.startswith("{}}", i):
                out.append(("char", "}", frozenset(mods)))
                mods = set()
                i += 3
                continue
            j = seq.find("}", i + 1)
            if j < 0:
                out.append(("text", seq[i:]))
                break
            token = seq[i + 1:j]
            i = j + 1
            _token(token, entry, mods, out)
            mods = set()
            continue
        out.append(("char", c, frozenset(mods)))
        mods = set()
        i += 1
    return out


def _token(token, entry, mods, out):
    up = token.upper()
    if up.startswith("REF:"):
        out.append(("text", resolve_refs(entry.db, "{" + token + "}")))
        return
    val = field_value(entry, up) if entry is not None else None
    if val is not None:
        if up == "PASSWORD":
            out.append(("pwgate",))  # Auto-Type checks for a password box here
        out.append(("text", val))
        return
    m = re.match(r"^(\S+?)(?:\s+|=)(\d+)$", token)
    name, count, is_eq = up, 1, False
    if m:
        name = m.group(1).upper()
        count = int(m.group(2))
        is_eq = "=" in token
    if name == "DELAY":
        out.append(("setdelay" if is_eq else "delay", count))
        return
    if name == "CLEARFIELD":
        out.append(("clearfield",))
        return
    if name in SPECIAL_KEYS:
        for _ in range(count):
            out.append(("key", SPECIAL_KEYS[name], frozenset(mods)))
        return
    if len(token.split()[0]) == 1 if token.split() else False:
        ch = token.split()[0]
        for _ in range(count):
            out.append(("char", ch, frozenset(mods)))
        return
    # unknown placeholder: ignore silently (KeePass would complain)
