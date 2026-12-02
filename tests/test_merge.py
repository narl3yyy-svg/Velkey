"""Merging two copies of a database (demo data only)."""
import datetime as dt

from tests.helpers import TempDir, demo_entry, fast_db, group
from velkey import kdbx, merge

PW = "demo-master"
T0 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)


def at(minutes):
    return T0 + dt.timedelta(minutes=minutes)


def stamp(node, minutes, tag="LastModificationTime"):
    kdbx._set_text(kdbx._times(node.el), tag, kdbx.fmt_time_iso(at(minutes)))


def edit(entry, minutes, **fields):
    """Edit like the UI does: old version into history, then new data."""
    entry.backup()
    for k, v in fields.items():
        setattr(entry, k, v)
    stamp(entry, minutes)


def find(db, title):
    hits = [e for e in db.all_entries(include_recycle=True) if e.title == title]
    return hits[0] if hits else None


def by_uuid(db, uid):
    return next((e for e in db.all_entries(include_recycle=True) if e.uuid == uid), None)


class MergeCase(TempDir):
    """`base` is saved once, then opened twice: `mine` and `theirs`."""

    def setUp(self):
        super().setUp()
        self.file = self.path("demo.kdbx")
        db = fast_db(self.file)
        g = group(db, "Internet")
        self.shop = demo_entry(g, "Example Shop")
        self.forum = demo_entry(g, "Demo Forum", "alex_demo", "demo-2", "https://forum.example.com/")
        for n in (self.shop, self.forum):
            for tag in ("CreationTime", "LastModificationTime", "LocationChanged"):
                stamp(n, 0, tag)
        for g in db.root_group.groups:
            for tag in ("CreationTime", "LastModificationTime", "LocationChanged"):
                stamp(g, 0, tag)
        db.save()
        self.mine = kdbx.Database.open(self.file, PW)
        self.theirs = kdbx.Database.open(self.file, PW)
        self.uid = find(self.mine, "Example Shop").uuid

    def merged(self):
        return merge.merge(self.mine, self.theirs)

    def roundtrip(self):
        """The merged database still saves and reopens (KDBX 4)."""
        self.mine.save(self.path("merged.kdbx"))
        return kdbx.Database.open(self.path("merged.kdbx"), PW)


class TestEntries(MergeCase):
    def test_identical_copies_change_nothing(self):
        r = self.merged()
        self.assertFalse(r.changed)
        self.assertFalse(self.mine.modified)

    def test_newer_edit_on_their_side_wins_and_mine_goes_to_history(self):
        edit(find(self.mine, "Example Shop"), 10, password="demo-mine")
        edit(find(self.theirs, "Example Shop"), 20, password="demo-theirs")
        r = self.merged()
        e = by_uuid(self.mine, self.uid)
        self.assertEqual(e.password, "demo-theirs")
        self.assertEqual([h.password for h in e.history()], ["demo-password-1", "demo-mine"])
        self.assertEqual(r.updated, ["Example Shop"])
        self.assertTrue(self.mine.modified)

    def test_newer_edit_on_my_side_is_kept_and_theirs_goes_to_history(self):
        edit(find(self.mine, "Example Shop"), 30, password="demo-mine")
        edit(find(self.theirs, "Example Shop"), 20, password="demo-theirs")
        r = self.merged()
        e = by_uuid(self.mine, self.uid)
        self.assertEqual(e.password, "demo-mine")
        self.assertEqual([h.password for h in e.history()], ["demo-password-1", "demo-theirs"])
        self.assertEqual(r.updated, [])

    def test_history_is_deduplicated(self):
        # both sides share the original version in history; it must appear once
        edit(find(self.mine, "Example Shop"), 10, password="demo-a")
        edit(find(self.theirs, "Example Shop"), 10, password="demo-a")
        self.merged()
        e = by_uuid(self.mine, self.uid)
        self.assertEqual([h.password for h in e.history()], ["demo-password-1"])
        self.merged()  # merging again changes nothing
        self.assertEqual(len(by_uuid(self.mine, self.uid).history()), 1)

    def test_history_limit_is_respected(self):
        kdbx._set_text(self.mine.meta, "HistoryMaxItems", "3")
        e = find(self.theirs, "Example Shop")
        for i in range(1, 8):
            edit(e, i, password="demo-%d" % i)
        self.merged()
        h = by_uuid(self.mine, self.uid).history()
        self.assertEqual(len(h), 3)
        self.assertEqual([x.password for x in h], ["demo-4", "demo-5", "demo-6"])  # newest kept

    def test_same_time_different_data_keeps_both(self):
        find(self.mine, "Example Shop").notes = "demo mine"
        find(self.theirs, "Example Shop").notes = "demo theirs"
        self.merged()
        e = by_uuid(self.mine, self.uid)
        self.assertEqual(e.notes, "demo mine")
        self.assertIn("demo theirs", [h.notes for h in e.history()])

    def test_new_entries_on_both_sides(self):
        demo_entry(group(self.theirs, "eMail"), "Sample Mail", "alex@example.org", "demo-3")
        demo_entry(group(self.mine, "General"), "Demo Notes", "alex", "demo-4")
        r = self.merged()
        self.assertEqual(r.added, ["Sample Mail"])
        self.assertEqual(find(self.mine, "Sample Mail").parent.name, "eMail")
        self.assertIsNotNone(find(self.mine, "Demo Notes"))

    def test_attachments_and_custom_icons_come_along(self):
        e = find(self.theirs, "Example Shop")
        edit(e, 10)
        e.set_attachments([("demo.txt", b"demo attachment")])
        icons = kdbx._sub(self.theirs.meta, "CustomIcons")
        ic = kdbx._sub(icons, "Icon")
        kdbx._sub(ic, "UUID", kdbx.new_uuid_b64())
        kdbx._sub(ic, "Data", kdbx.b64(b"\x89PNG demo"))
        e.custom_icon_uuid = kdbx._text(ic, "UUID")
        r = self.merged()
        self.assertEqual(r.icons_added, 1)
        back = by_uuid(self.roundtrip(), self.uid)
        self.assertEqual(back.attachments(), [("demo.txt", b"demo attachment")])
        self.assertEqual(back.db.custom_icon(back.custom_icon_uuid), b"\x89PNG demo")


class TestDeletions(MergeCase):
    def delete(self, db, title, minutes):
        log = kdbx.ChangeLog(db)
        log.remove(find(db, title))
        for d in db.root.find("Root/DeletedObjects"):
            kdbx._set_text(d, "DeletionTime", kdbx.fmt_time_iso(at(minutes)))

    def test_their_deletion_removes_my_unchanged_entry(self):
        self.delete(self.theirs, "Demo Forum", 10)
        r = self.merged()
        self.assertIsNone(find(self.mine, "Demo Forum"))
        self.assertEqual(r.deleted, ["Demo Forum"])
        forum_uid = kdbx._text(self.theirs.root.find("Root/DeletedObjects/DeletedObject"), "UUID")
        uids = [kdbx._text(d, "UUID") for d in self.mine.root.find("Root/DeletedObjects")]
        self.assertEqual(uids, [forum_uid])  # the deletion record is kept for the next sync
        self.assertIsNotNone(by_uuid(self.mine, self.uid))  # the other entry is untouched
        self.assertIsNone(find(self.roundtrip(), "Demo Forum"))

    def test_my_edit_after_their_deletion_wins(self):
        self.delete(self.theirs, "Demo Forum", 10)
        edit(find(self.mine, "Demo Forum"), 20, password="demo-new")
        self.merged()
        self.assertEqual(find(self.mine, "Demo Forum").password, "demo-new")

    def test_their_edit_after_my_deletion_brings_it_back(self):
        self.delete(self.mine, "Demo Forum", 10)
        edit(find(self.theirs, "Demo Forum"), 20, password="demo-new")
        r = self.merged()
        self.assertEqual(find(self.mine, "Demo Forum").password, "demo-new")
        self.assertEqual(r.added, ["Demo Forum"])

    def test_my_deletion_is_not_undone_by_their_old_copy(self):
        self.delete(self.mine, "Demo Forum", 10)
        r = self.merged()
        self.assertIsNone(find(self.mine, "Demo Forum"))
        self.assertFalse(r.added)

    def test_deleted_group_goes_only_when_empty(self):
        g = group(self.theirs, "Internet")
        log = kdbx.ChangeLog(self.theirs)
        log.remove(g)
        for d in self.theirs.root.find("Root/DeletedObjects"):
            kdbx._set_text(d, "DeletionTime", kdbx.fmt_time_iso(at(10)))
        edit(find(self.mine, "Example Shop"), 20, password="demo-new")  # still in use on my side
        self.merged()
        self.assertIsNotNone(group(self.mine, "Internet"))
        self.assertIsNone(find(self.mine, "Demo Forum"))
        self.assertEqual(find(self.mine, "Example Shop").password, "demo-new")

    def test_deleted_group_and_all_its_entries(self):
        log = kdbx.ChangeLog(self.theirs)
        log.remove(group(self.theirs, "Internet"))
        for d in self.theirs.root.find("Root/DeletedObjects"):
            kdbx._set_text(d, "DeletionTime", kdbx.fmt_time_iso(at(10)))
        self.merged()
        self.assertNotIn("Internet", [g.name for g in self.mine.root_group.groups])
        self.assertEqual(self.mine.all_entries(), [])
        self.roundtrip()


class TestGroupsAndMoves(MergeCase):
    def test_their_move_is_newer(self):
        e = find(self.theirs, "Example Shop")
        e.move_to(group(self.theirs, "Homebanking"))
        stamp(e, 10, "LocationChanged")
        r = self.merged()
        self.assertEqual(by_uuid(self.mine, self.uid).parent.name, "Homebanking")
        self.assertEqual(r.moved, ["Example Shop"])

    def test_my_later_move_is_kept(self):
        e = find(self.theirs, "Example Shop")
        e.move_to(group(self.theirs, "Homebanking"))
        stamp(e, 10, "LocationChanged")
        m = find(self.mine, "Example Shop")
        m.move_to(group(self.mine, "General"))
        stamp(m, 20, "LocationChanged")
        self.merged()
        self.assertEqual(by_uuid(self.mine, self.uid).parent.name, "General")

    def test_move_and_edit_on_different_sides(self):
        e = find(self.theirs, "Example Shop")
        e.move_to(group(self.theirs, "Homebanking"))
        stamp(e, 10, "LocationChanged")
        edit(find(self.mine, "Example Shop"), 20, password="demo-new")
        self.merged()
        m = by_uuid(self.mine, self.uid)
        self.assertEqual((m.parent.name, m.password), ("Homebanking", "demo-new"))

    def test_moved_group_and_new_subgroup(self):
        g = group(self.theirs, "eMail")
        g.move_to(group(self.theirs, "Internet"))
        stamp(g, 10, "LocationChanged")
        sub = g.add_group("Demo Lists")
        demo_entry(sub, "List Archive", "alex", "demo-5")
        self.merged()
        inet = group(self.mine, "Internet")
        mail = next(x for x in inet.groups if x.name == "eMail")
        self.assertEqual([x.name for x in mail.groups], ["Demo Lists"])
        self.assertEqual(find(self.mine, "List Archive").parent.name, "Demo Lists")
        self.roundtrip()

    def test_newer_group_rename(self):
        g = group(self.theirs, "General")
        g.name = "Everyday"
        stamp(g, 10)
        r = self.merged()
        self.assertIn("Everyday", [x.name for x in self.mine.root_group.groups])
        self.assertEqual(r.groups_updated, ["Everyday"])

    def test_unrelated_database_is_merged_under_my_root(self):
        other = fast_db(self.path("other.kdbx"), name="Other")
        demo_entry(group(other, "Internet"), "Other Shop", "alex", "demo-6")
        merge.merge(self.mine, other)
        self.assertIsNotNone(find(self.mine, "Other Shop"))
        self.assertIsNotNone(find(self.mine, "Example Shop"))
        self.assertEqual(self.mine.name, "Demo")
        self.roundtrip()

    def test_reopen_with_in_memory_key(self):
        other = kdbx.Database.open_like(self.mine, self.file)
        self.assertEqual(sorted(e.title for e in other.all_entries()), ["Demo Forum", "Example Shop"])

    def test_summary(self):
        demo_entry(group(self.theirs, "eMail"), "Sample Mail", "alex@example.org", "demo-3")
        self.assertEqual(self.merged().summary(), "1 entry added")


try:
    from tests.helpers import HAVE_GI
    if HAVE_GI:
        from velkey import dialogs as _dialogs, window as _window
except Exception:  # noqa
    HAVE_GI = False


class _Cfg:
    def __init__(self, **kw):
        self.kw = kw

    def get(self, k, d=None):
        return self.kw.get(k, d)


def _stub_window(db):
    """Just enough of MainWindow to run its real save / merge code."""
    from unittest import mock
    W = _window.MainWindow

    class Stub:
        save = W.save
        _merge_from_disk = W._merge_from_disk
        _open_other = W._open_other

        def __init__(self):
            self.db = db
            self.doc = mock.Mock(pending=[], dirty=True)
            self.config = _Cfg(backup_on_save=False)
            self._backed_up = set()
            self.status = ""

        def _run_busy(self, text, fn, done):
            done(fn())

        def set_status(self, text, *a):
            self.status = text

        selected_group = lambda self: None
        refresh_all = update_title = _default_status = lambda self, *a: None
        _confirm_expensive_kdf = lambda self, e: False
    return Stub()


class TestSaveOverChangedFile(MergeCase):
    def setUp(self):
        super().setUp()
        if not HAVE_GI:
            self.skipTest("PyGObject / GTK 3 not installed")
        # another program adds an entry and saves
        demo_entry(group(self.theirs, "eMail"), "Sample Mail", "alex@example.org", "demo-3")
        self.theirs.save()
        edit(find(self.mine, "Example Shop"), 30, password="demo-mine")
        self.mine.modified = True

    def titles_on_disk(self):
        return sorted(e.title for e in kdbx.Database.open(self.file, PW).all_entries())

    def run_save(self, choice):
        from unittest import mock
        w = _stub_window(self.mine)
        with mock.patch.object(_dialogs, "ask_changed_on_disk", return_value=choice), \
                mock.patch.object(_dialogs, "error") as err:
            ok = w.save()
        return ok, w, err

    def test_merge_and_save_keeps_both_sides(self):
        ok, w, err = self.run_save("merge")
        self.assertTrue(ok, err.call_args)
        self.assertEqual(self.titles_on_disk(), ["Demo Forum", "Example Shop", "Sample Mail"])
        back = kdbx.Database.open(self.file, PW)
        self.assertEqual(find(back, "Example Shop").password, "demo-mine")
        self.assertIn("1 entry added", w.status)

    def test_overwrite_drops_their_change(self):
        ok, _w, _err = self.run_save("overwrite")
        self.assertTrue(ok)
        self.assertEqual(self.titles_on_disk(), ["Demo Forum", "Example Shop"])

    def test_cancel_writes_nothing(self):
        ok, _w, _err = self.run_save("cancel")
        self.assertFalse(ok)
        self.assertEqual(self.titles_on_disk(), ["Demo Forum", "Example Shop", "Sample Mail"])
        self.assertEqual(find(kdbx.Database.open(self.file, PW), "Example Shop").password, "demo-password-1")

    def test_new_master_key_on_disk_is_reported(self):
        self.theirs.set_credentials("demo-other-master", None)
        self.theirs.save()
        ok, _w, err = self.run_save("merge")
        self.assertFalse(ok)
        self.assertIn("different master password", err.call_args[0][2])
