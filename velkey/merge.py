"""Merge one KeePass database into another (KeePassXC-compatible rules).

Pure data code, no GTK. `merge(target, source)` changes `target` in place:

* Entries and groups are matched by UUID. Neither side's tree is trusted to
  be "the" layout: each object goes where its newer location says
  (Times/LocationChanged).
* Entry contents: the version with the newer LastModificationTime wins; the
  losing version is kept in the entry's history. Both histories are united,
  versions with the same modification time are kept once, and the target
  database's history limits are applied.
* Group properties (name, notes, icon…): the newer LastModificationTime wins.
* Objects only one side has are copied in, unless the other side deleted
  them (DeletedObjects) after their last change.
* Deletions on either side are applied when the deleted object was not
  changed or moved afterwards; a group is only deleted once it is empty.
  Deletion records are united.
* Custom icons and attachments are copied over as needed. The target keeps
  its own master key, encryption and other database settings.
"""
import copy
import xml.etree.ElementTree as ET

from . import kdbx
from .kdbx import _EPOCH, _set_text, _sub, _text, fmt_time_iso, parse_time

_NODE = ("Entry", "Group")


class MergeReport:
    def __init__(self):
        self.added = []      # titles / names copied in
        self.updated = []    # entries whose newer version came from the other file
        self.moved = []
        self.deleted = []
        self.groups_added = []
        self.groups_updated = []
        self.icons_added = 0

    @property
    def changed(self):
        return bool(self.added or self.updated or self.moved or self.deleted or self.groups_added
                    or self.groups_updated or self.icons_added)

    def summary(self):
        parts = []
        for n, one, many in ((len(self.added), "entry added", "entries added"),
                             (len(self.updated), "entry updated", "entries updated"),
                             (len(self.moved), "item moved", "items moved"),
                             (len(self.deleted), "item deleted", "items deleted"),
                             (len(self.groups_added), "group added", "groups added"),
                             (len(self.groups_updated), "group updated", "groups updated"),
                             (self.icons_added, "icon added", "icons added")):
            if n:
                parts.append("%d %s" % (n, one if n == 1 else many))
        return ", ".join(parts) if parts else "no changes"


# ------------------------------------------------------------------ helpers
def _time(el, tag):
    t = el.find("Times")
    d = parse_time(_text(t, tag)) if t is not None else None
    return d or _EPOCH


def _modified(el):
    return _time(el, "LastModificationTime")


def _moved(el):
    return _time(el, "LocationChanged")


def _touched(el):
    return max(_modified(el), _moved(el))


def _index(db):
    """uuid -> (element, parent element) for live entries and groups (no history)."""
    out = {}

    def walk(g, parent):
        out.setdefault(_text(g, "UUID"), (g, parent))
        for c in g:
            if c.tag in _NODE:
                if c.tag == "Group":
                    walk(c, g)
                else:
                    out.setdefault(_text(c, "UUID"), (c, g))
    walk(db.root.find("Root/Group"), None)
    return out


def _deletions(db):
    do = db.root.find("Root/DeletedObjects")
    out = {}
    if do is not None:
        for d in do.findall("DeletedObject"):
            uid = _text(d, "UUID")
            when = parse_time(_text(d, "DeletionTime")) or _EPOCH
            if uid and (uid not in out or when > out[uid]):
                out[uid] = when
    return out


def _props(el):
    """Children that are not sub-entries/groups/history."""
    return [c for c in el if c.tag not in _NODE and c.tag != "History"]


def _content_key(el):
    """Comparable form of an entry's data, ignoring history and use counters."""
    s = copy.deepcopy(el)
    for c in list(s):
        if c.tag == "History":
            s.remove(c)
    t = s.find("Times")
    if t is not None:  # keep expiry, which is data; drop the bookkeeping times
        for x in list(t):
            if x.tag not in ("Expires", "ExpiryTime"):
                t.remove(x)
    return ET.tostring(s)


def _snapshot(el):
    s = copy.deepcopy(el)
    h = s.find("History")
    if h is not None:
        s.remove(h)
    return s


def _insert_entry(group_el, el):
    idx = next((i for i, c in enumerate(group_el) if c.tag == "Group"), len(group_el))
    group_el.insert(idx, el)


class _Merger:
    def __init__(self, target, source):
        self.t, self.s = target, source
        self.report = MergeReport()
        self.dirty = False  # changes the report does not list (history, times)
        self.tdel, self.sdel = _deletions(target), _deletions(source)
        self.tidx = _index(target)
        self.troot = target.root.find("Root/Group")
        self.sroot = source.root.find("Root/Group")

    # -- copying from source
    def _import_refs(self, el):
        """Point attachment references of an element copied from the source
        at the target's binary pool, and bring its custom icons along."""
        for v in el.iter("Value"):
            ref = v.get("Ref")
            if ref is None:
                continue
            try:
                raw, prot = self.s.binaries[int(ref)]
            except (ValueError, IndexError):
                raw, prot = b"", False
            self.t.binaries.append([raw, prot])
            v.set("Ref", str(len(self.t.binaries) - 1))
        for c in el.iter("CustomIconUUID"):
            self._copy_icon(c.text)
        return el

    def _copy_icon(self, uid):
        if not uid or self.t.custom_icon(uid) is not None:
            return
        src = self.s.meta.find("CustomIcons")
        if src is None:
            return
        for ic in src.findall("Icon"):
            if _text(ic, "UUID") == uid:
                dst = self.t.meta.find("CustomIcons")
                if dst is None:
                    dst = _sub(self.t.meta, "CustomIcons")
                dst.append(copy.deepcopy(ic))
                self.report.icons_added += 1
                return

    def _target_parent(self, s_parent):
        """The target group matching a source group, or its nearest matched
        ancestor (the target root at worst)."""
        p = s_parent
        while p is not None:
            if p is self.sroot:
                return self.troot
            hit = self.tidx.get(_text(p, "UUID"))
            if hit is not None and hit[0].tag == "Group":
                return hit[0]
            p = self.sparents.get(p)
        return self.troot

    def _is_inside(self, el, ancestor):
        p = el
        while p is not None:
            if p is ancestor:
                return True
            p = self.tparents().get(p)
        return False

    def tparents(self):
        return {c: p for p in self.t.root.iter() for c in p}

    # -- passes
    def run(self):
        self.sparents = {c: p for p in self.s.root.iter() for c in p}
        self._merge_root()
        self._groups(self.sroot)
        self._entries(self.sroot)
        self._apply_deletions()
        self._unite_deletions()
        self._icons()
        self._recycle_bin()
        self.t.invalidate()
        if self.report.changed or self.dirty:
            self.t.modified = True
        return self.report

    def _merge_root(self):
        # same database on both sides: root properties follow the newer one
        if _text(self.sroot, "UUID") == _text(self.troot, "UUID") and _modified(self.sroot) > _modified(self.troot):
            self._copy_props(self.sroot, self.troot)

    def _copy_props(self, src, dst):
        keep_moved = _text(dst.find("Times"), "LocationChanged") if dst.find("Times") is not None else ""
        for c in _props(dst):
            dst.remove(c)
        for i, c in enumerate(_props(src)):
            dst.insert(i, self._import_refs(copy.deepcopy(c)))
        t = dst.find("Times")
        if t is not None and keep_moved:
            _set_text(t, "LocationChanged", keep_moved)

    def _groups(self, s_group):
        for sg in [c for c in s_group if c.tag == "Group"]:
            uid = _text(sg, "UUID")
            hit = self.tidx.get(uid)
            if hit is not None and hit[0].tag == "Group":
                tg = hit[0]
                if _moved(sg) > _moved(tg):
                    dest = self._target_parent(s_group)
                    if dest is not hit[1] and not self._is_inside(dest, tg):
                        if hit[1] is not None:
                            hit[1].remove(tg)
                        dest.append(tg)
                        _set_text(kdbx._times(tg), "LocationChanged", fmt_time_iso(_moved(sg)))
                        self.tidx[uid] = (tg, dest)
                        self.report.moved.append(_text(tg, "Name"))
                if _modified(sg) > _modified(tg):
                    self._copy_props(sg, tg)
                    self.report.groups_updated.append(_text(tg, "Name"))
            elif uid in self.tdel and self.tdel[uid] >= _touched(sg):
                pass  # deleted here after its last change; children are judged one by one
            else:
                dest = self._target_parent(s_group)
                ng = ET.Element("Group")
                for c in _props(sg):
                    ng.append(self._import_refs(copy.deepcopy(c)))
                dest.append(ng)
                self.tidx[uid] = (ng, dest)
                self.report.groups_added.append(_text(ng, "Name"))
            self._groups(sg)

    def _entries(self, s_group):
        for c in list(s_group):
            if c.tag == "Group":
                self._entries(c)
            elif c.tag == "Entry":
                self._entry(c, s_group)

    def _entry(self, se, s_group):
        uid = _text(se, "UUID")
        hit = self.tidx.get(uid)
        if hit is None or hit[0].tag != "Entry":
            if uid in self.tdel and self.tdel[uid] >= _touched(se):
                return  # deleted here after its last change
            dest = self._target_parent(s_group)
            ne = self._import_refs(copy.deepcopy(se))
            _insert_entry(dest, ne)
            self.tidx[uid] = (ne, dest)
            self.report.added.append(_text_field(ne, "Title"))
            return
        te, tparent = hit
        new_moved = max(_moved(se), _moved(te))
        if _moved(se) > _moved(te):
            dest = self._target_parent(s_group)
            if dest is not tparent:
                tparent.remove(te)
                _insert_entry(dest, te)
                self.tidx[uid] = (te, dest)
                self.report.moved.append(_text_field(te, "Title"))
        same = _content_key(se) == _content_key(te)
        source_newer = _modified(se) > _modified(te)
        loser = None
        if not same:
            loser = (_snapshot(te), False) if source_newer else (_snapshot(se), True)
        before = [_content_key(x) + _modified(x).isoformat().encode()
                  for x in (te.find("History") if te.find("History") is not None else [])]
        history = self._history_union(te, se, loser)
        if source_newer:
            # newer data (or, with the same data, just the newer times) from the source
            keep = [c for c in te if c.tag == "History"]
            for c in list(te):
                te.remove(c)
            for c in se:
                if c.tag != "History":
                    te.append(self._import_refs(copy.deepcopy(c)))
            for c in keep:
                te.append(c)
            if not same:
                self.report.updated.append(_text_field(te, "Title"))
            else:
                self.dirty = True
        h = te.find("History")
        if h is not None:
            te.remove(h)
        h = _sub(te, "History")
        for x in history:
            h.append(x)
        _set_text(kdbx._times(te), "LocationChanged", fmt_time_iso(new_moved))
        kdbx.Entry(self.t, te).trim_history()
        after = [_content_key(x) + _modified(x).isoformat().encode() for x in te.find("History")]
        if after != before:
            self.dirty = True

    def _history_union(self, te, se, loser):
        """Both histories plus the losing version, oldest first. Versions with
        the same modification time are kept once (the target's copy), except
        that a losing version with different data is never dropped."""
        th, sh = te.find("History"), se.find("History")
        seen = {}
        out = []
        for x in (th.findall("Entry") if th is not None else []):
            if _modified(x) not in seen:
                seen[_modified(x)] = [_content_key(x)]
                out.append(x)
        for x in (sh.findall("Entry") if sh is not None else []):
            if _modified(x) not in seen:
                seen[_modified(x)] = [_content_key(x)]
                out.append(self._import_refs(copy.deepcopy(x)))
        if loser is not None:
            el, from_source = loser
            key = _content_key(el)
            if key not in seen.get(_modified(el), []):
                out.append(self._import_refs(el) if from_source else el)
        out.sort(key=_modified)  # stable: equal times keep the order above
        return out

    def _apply_deletions(self):
        tparents = self.tparents()
        groups = []
        for uid, when in self.sdel.items():
            hit = self.tidx.get(uid)
            if hit is None:
                continue
            el = hit[0]
            if el is self.troot or _touched(el) > when:
                continue
            if el.tag == "Entry":
                p = tparents.get(el)
                if p is not None:
                    p.remove(el)
                    self.report.deleted.append(_text_field(el, "Title"))
                del self.tidx[uid]
            else:
                groups.append(el)
        # deepest groups first; a group goes only once nothing is left in it
        depth = {}
        for g in groups:
            d, p = 0, g
            while p is not None:
                p = tparents.get(p)
                d += 1
            depth[id(g)] = d
        for g in sorted(groups, key=lambda g: -depth[id(g)]):
            if any(c.tag in _NODE for c in g):
                continue
            p = tparents.get(g)
            if p is not None:
                p.remove(g)
                self.report.deleted.append(_text(g, "Name"))
                self.tidx.pop(_text(g, "UUID"), None)

    def _unite_deletions(self):
        """Add the source's deletion records the target lacks (or a later time
        for one it has). Existing records are updated in place, never
        replaced, so undo of an unsaved deletion keeps working."""
        root = self.t.root.find("Root")
        do = root.find("DeletedObjects")
        if do is None:
            do = _sub(root, "DeletedObjects")
        mine = {_text(d, "UUID"): d for d in do.findall("DeletedObject")}
        for uid, when in sorted(self.sdel.items(), key=lambda kv: kv[1]):
            d = mine.get(uid)
            if d is None:
                d = _sub(do, "DeletedObject")
                _sub(d, "UUID", uid)
                _sub(d, "DeletionTime", fmt_time_iso(when))
                self.dirty = True
            elif when > self.tdel.get(uid, _EPOCH):
                _set_text(d, "DeletionTime", fmt_time_iso(when))
                self.dirty = True

    def _icons(self):
        src = self.s.meta.find("CustomIcons")
        if src is None:
            return
        for ic in src.findall("Icon"):
            uid = _text(ic, "UUID")
            if uid not in self.tdel:
                self._copy_icon(uid)

    def _recycle_bin(self):
        if self.t.recycle_bin() is not None:
            return
        uid = self.s.meta_get("RecycleBinUUID")
        hit = self.tidx.get(uid)
        if uid and hit is not None and hit[0].tag == "Group":
            _set_text(self.t.meta, "RecycleBinUUID", uid)


def _text_field(entry_el, key):
    for s in entry_el.findall("String"):
        if _text(s, "Key") == key:
            return _text(s, "Value")
    return ""


def merge(target, source):
    """Merge `source` into `target` (both open kdbx.Database objects).
    Returns a MergeReport; `target.modified` is set when anything changed."""
    return _Merger(target, source).run()
