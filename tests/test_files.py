"""Private config file and durable database saves (demo data only)."""
import json
import os
import stat
from unittest import mock

from tests.helpers import TempDir, fast_db
from velkey import config, fsutil, kdbx


class TestConfigPermissions(TempDir):
    def make(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.dir}):
            return config.Config()

    def test_new_config_is_private(self):
        c = self.make()
        c.set("last_file", "~/Demo.kdbx")
        self.assertEqual(stat.S_IMODE(os.stat(c.dir).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(c.path).st_mode), 0o600)
        with open(c.path) as f:
            self.assertEqual(json.load(f)["last_file"], "~/Demo.kdbx")
        self.assertFalse(os.path.exists(c.path + ".tmp"))

    def test_existing_open_folder_and_file_are_tightened(self):
        d = os.path.join(self.dir, "velkey")
        os.makedirs(d)
        os.chmod(d, 0o755)
        p = os.path.join(d, "config.json")
        with open(p, "w") as f:
            f.write("{}")
        os.chmod(p, 0o644)
        c = self.make()
        c.set("open_last", True)
        self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)

    def test_leftover_tmp_link_is_not_written_through(self):
        c = self.make()
        c.save()
        target = self.path("elsewhere")
        with open(target, "w") as f:
            f.write("untouched")
        os.symlink(target, c.path + ".tmp")
        c.set("open_last", False)
        with open(target) as f:
            self.assertEqual(f.read(), "untouched")


class TestLegacyConfig(TempDir):
    def legacy(self, data):
        d = os.path.join(self.dir, "pass" + "key")
        os.makedirs(d)
        with open(os.path.join(d, "config.json"), "w") as f:
            json.dump(data, f)
        return os.path.join(d, "config.json")

    def make(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.dir}):
            return config.Config()

    def test_old_settings_are_moved_to_the_new_place_on_load(self):
        old = self.legacy({"last_file": "~/Demo.kdbx", "clipboard_timeout": 20})
        c = self.make()
        self.assertEqual(c.get("clipboard_timeout"), 20)
        with open(c.path) as f:
            self.assertEqual(json.load(f)["last_file"], "~/Demo.kdbx")
        self.assertEqual(stat.S_IMODE(os.stat(c.path).st_mode), 0o600)
        self.assertTrue(os.path.exists(old))  # the old file is left alone

    def test_new_settings_win_over_old_ones(self):
        self.legacy({"clipboard_timeout": 20})
        c = self.make()
        c.set("clipboard_timeout", 30)
        self.assertEqual(self.make().get("clipboard_timeout"), 30)

    def test_nothing_written_without_old_settings(self):
        c = self.make()
        self.assertFalse(os.path.exists(c.path))


class TestDurableSave(TempDir):
    def test_directory_is_fsynced_after_rename(self):
        path = self.path("demo.kdbx")
        db = fast_db(path)
        calls = []
        real_replace = os.replace

        def replace(a, b):
            calls.append("replace")
            real_replace(a, b)
        with mock.patch.object(kdbx.os, "replace", side_effect=replace), \
                mock.patch.object(fsutil, "fsync_dir", side_effect=lambda p: calls.append(("fsync_dir", p))):
            db.save()
        self.assertEqual(calls, ["replace", ("fsync_dir", path)])

    def test_fsync_dir_is_quiet_on_errors(self):
        fsutil.fsync_dir(self.path("missing/dir/file"))  # no exception
        fsutil.fsync_dir(self.path("file"))
