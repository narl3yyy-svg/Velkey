"""Password health report (demo data only)."""
import datetime as dt
import os
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import TempDir, demo_entry, fast_db, group
from velkey import health, kdbx

NOW = dt.datetime(2026, 12, 1, 12, 0, tzinfo=dt.timezone.utc)
STRONG = "xK9#mQ2$vL7@nP4!wR8&"


def set_time(e, when, tag="LastModificationTime"):
    kdbx._set_text(kdbx._times(e.el), tag, kdbx.fmt_time_iso(when))


def kinds(findings, title=None):
    return sorted(f.kind for f in findings if title is None or f.entry.title == title)


class TestEstimate(unittest.TestCase):
    def test_common_and_patterned_passwords_are_weak(self):
        for pw in ("123456", "password", "Password1!", "P@ssw0rd", "qwertyuiop", "aaaaaaaaaaaa", "abcdefgh12345678"):
            with self.subTest(pw=pw):
                self.assertLess(health.estimate_bits(pw), health.WEAK_BITS)

    def test_random_and_long_passphrases_are_strong(self):
        for pw in (STRONG, "correct horse battery staple", "Tr0ub4dor&3-demo"):
            with self.subTest(pw=pw):
                self.assertGreaterEqual(health.estimate_bits(pw), health.WEAK_BITS)

    def test_empty(self):
        self.assertEqual(health.estimate_bits(""), 0)


class TestReport(TempDir):
    def setUp(self):
        super().setUp()
        self.db = fast_db(self.path("demo.kdbx"))
        self.g = group(self.db, "Internet")

    def entry(self, title, password, modified=NOW - dt.timedelta(days=10)):
        e = demo_entry(self.g, title, "alex@example.com", password)
        set_time(e, modified)
        return e

    def check(self, **kw):
        return health.check(self.db, now=NOW, **kw)

    def test_healthy_entry_has_no_findings(self):
        self.entry("Example Shop", STRONG)
        self.assertEqual(self.check(), [])
        self.assertEqual(health.summary([]), "No problems found.")

    def test_empty_weak_and_reused(self):
        self.entry("Empty", "")
        self.entry("Weak", "password1")
        self.entry("Shop A", STRONG)
        self.entry("Shop B", STRONG)
        f = self.check()
        self.assertEqual(kinds(f, "Empty"), ["empty"])
        self.assertEqual(kinds(f, "Weak"), ["weak"])
        self.assertEqual(kinds(f, "Shop A"), ["reused"])
        self.assertIn("same as 1 other entry", [x.detail for x in f if x.entry.title == "Shop B"])
        self.assertEqual(f[0].kind, "empty")  # worst first

    def test_empty_passwords_are_not_reuse(self):
        self.entry("Empty A", "")
        self.entry("Empty B", "")
        self.assertEqual(kinds(self.check()), ["empty", "empty"])

    def test_old_uses_the_time_the_password_was_set(self):
        e = self.entry("Example Shop", STRONG, NOW - dt.timedelta(days=800))
        # a later edit of the notes only: the password itself is still old
        e.backup()
        e.notes = "demo notes"
        set_time(e, NOW - dt.timedelta(days=5))
        self.assertEqual(kinds(self.check(), "Example Shop"), ["old"])
        # a new password clears it
        e.backup()
        e.password = STRONG + "-new"
        set_time(e, NOW - dt.timedelta(days=1))
        self.assertEqual(kinds(self.check(), "Example Shop"), [])

    def test_old_check_can_be_turned_off_and_tuned(self):
        self.entry("Example Shop", STRONG, NOW - dt.timedelta(days=100))
        self.assertEqual(self.check(), [])
        self.assertEqual(kinds(self.check(max_age_months=3)), ["old"])
        self.assertEqual(self.check(max_age_months=0), [])

    def test_expired_and_expiring(self):
        a = self.entry("Expired", STRONG + "a")
        a.set_expiry(True, NOW - dt.timedelta(days=1))
        b = self.entry("Soon", STRONG + "b")
        b.set_expiry(True, NOW + dt.timedelta(days=3))
        c = self.entry("Later", STRONG + "c")
        c.set_expiry(True, NOW + dt.timedelta(days=60))
        f = self.check()
        self.assertEqual(kinds(f, "Expired"), ["expired"])
        self.assertEqual(kinds(f, "Soon"), ["expiring"])
        self.assertEqual(kinds(f, "Later"), [])

    def test_recycle_bin_is_left_out(self):
        e = self.entry("Deleted", "123456")
        log = kdbx.ChangeLog(self.db)
        log.move(e, log.recycle_bin())
        self.assertEqual(self.check(), [])

    def test_keepassxc_exclude_flag(self):
        e = self.entry("Known Weak", "123456")
        health.set_excluded(e)
        self.assertTrue(health.excluded(e))
        self.assertEqual(self.check(), [])
        self.assertEqual(kinds(self.check(include_excluded=True)), ["weak"])
        # survives a save in KeePassXC's format and can be cleared again
        self.db.save()
        back = kdbx.Database.open(self.path("demo.kdbx"), "demo-master")
        b = back.all_entries()[0]
        self.assertTrue(health.excluded(b))
        cd = b.el.find("CustomData/Item")
        self.assertEqual((kdbx._text(cd, "Key"), kdbx._text(cd, "Value")), ("KnownBad", "true"))
        health.set_excluded(b, False)
        self.assertFalse(health.excluded(b))
        self.assertIsNone(b.el.find("CustomData"))

    def test_report_writes_nothing(self):
        self.entry("Weak", "123456")
        self.db.save()
        before = Path(self.path("demo.kdbx")).read_bytes()
        listing = sorted(os.listdir(self.dir))
        with mock.patch("builtins.open", side_effect=AssertionError("report must not open files")):
            self.check()
        self.assertFalse(self.db.modified)
        self.assertEqual(Path(self.path("demo.kdbx")).read_bytes(), before)
        self.assertEqual(sorted(os.listdir(self.dir)), listing)

    def test_summary(self):
        self.entry("Weak", "123456")
        self.entry("Empty", "")
        self.assertEqual(health.summary(self.check()), "1 no password, 1 weak")
