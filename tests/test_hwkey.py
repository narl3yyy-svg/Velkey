"""Hardware key (YubiKey HMAC-SHA1) unlock, with a software key (demo data only)."""
import hashlib
import hmac
import subprocess
import unittest
from unittest import mock

from tests.helpers import TempDir, demo_entry, fast_db, group
from tests.test_kdbx_hardening import write_kdbx3
from velkey import crypto, hwkey, kdbx

PW = "demo-master"


class SoftYubiKey:
    """Behaves like a YubiKey slot in HMAC-SHA1 'variable input' mode:
    trailing copies of the last challenge byte are not signed."""

    def __init__(self, secret=b"demo-secret-0123456789"):
        self.secret = secret
        self.calls = 0

    def respond(self, challenge64):
        assert len(challenge64) == 64
        data = challenge64.rstrip(challenge64[-1:])
        self.calls += 1
        return hmac.new(self.secret, data, hashlib.sha1).digest()

    def challenger(self):
        return lambda seed: self.respond(hwkey.pad(seed))


class TestPadding(unittest.TestCase):
    def test_keepassxc_padding(self):
        self.assertEqual(hwkey.pad(b"\x01" * 32), b"\x01" * 32 + b"\x20" * 32)
        self.assertEqual(hwkey.pad(b"a" * 63), b"a" * 63 + b"\x01")
        self.assertEqual(hwkey.pad(b"a" * 64), b"a" * 64)
        self.assertEqual(len(hwkey.pad(b"")), 64)


class TestKdbx4(TempDir):
    def setUp(self):
        super().setUp()
        self.file = self.path("demo.kdbx")
        self.key = SoftYubiKey()
        db = fast_db(self.file)
        db.set_credentials(PW, None, self.key.challenger())
        demo_entry(group(db, "Internet"))
        db.save()
        self.saved = db

    def test_reopens_with_the_same_key(self):
        db = kdbx.Database.open(self.file, PW, challenge=self.key.challenger())
        self.assertEqual([e.title for e in db.all_entries()], ["Example Shop"])
        self.assertTrue(db.uses_hardware_key)

    def test_password_alone_or_another_key_fails(self):
        with self.assertRaises(kdbx.InvalidKey):
            kdbx.Database.open(self.file, PW)
        with self.assertRaises(kdbx.InvalidKey):
            kdbx.Database.open(self.file, PW, challenge=SoftYubiKey(b"other-demo-secret").challenger())

    def test_composite_key_matches_keepassxc_formula(self):
        # KeePassXC: SHA256(SHA256(pw) || SHA256(HMAC-SHA1(kdf seed))) goes into the KDF
        db = kdbx.Database.open(self.file, PW, challenge=self.key.challenger())
        seed = db.kdf["S"][1]
        signed = seed.rstrip(b"\x20")  # the key ignores the 0x20 padding (and, as in KeePassXC, a seed's own trailing 0x20s)
        resp = hmac.new(self.key.secret, signed, hashlib.sha1).digest()
        composite = hashlib.sha256(hashlib.sha256(PW.encode()).digest() + hashlib.sha256(resp).digest()).digest()
        k = db.kdf_settings()
        expect = crypto.argon2(composite, seed, k["iterations"], k["memory"] // 1024, k["parallelism"])
        self.assertEqual(db._transformed, expect)

    def test_saving_again_reuses_the_derived_key(self):
        db = kdbx.Database.open(self.file, PW, challenge=self.key.challenger())
        before = self.key.calls
        db.save()
        self.assertEqual(self.key.calls, before)  # no touch needed for a normal save
        kdbx.Database.open(self.file, PW, challenge=self.key.challenger())

    def test_remove_hardware_key(self):
        db = kdbx.Database.open(self.file, PW, challenge=self.key.challenger())
        db.set_credentials(PW, None)
        db.save()
        self.assertFalse(kdbx.Database.open(self.file, PW).uses_hardware_key)

    def test_create_with_hardware_key(self):
        path = self.path("new.kdbx")
        db = kdbx.Database.create(path, PW, None, "Demo", challenge=self.key.challenger())
        db.set_kdf(kdbx.KDF_ARGON2D, iterations=2, memory=1024 * 1024, parallelism=1)
        db.save()
        kdbx.Database.open(path, PW, challenge=self.key.challenger())
        with self.assertRaises(kdbx.InvalidKey):
            kdbx.Database.open(path, PW)

    def test_open_like_asks_the_same_key(self):
        db = kdbx.Database.open(self.file, PW, challenge=self.key.challenger())
        other = kdbx.Database.open_like(db)
        self.assertEqual(len(other.all_entries()), 1)

    def test_key_errors_surface(self):
        def broken(seed):
            raise hwkey.HwKeyError("The hardware key did not answer")
        with self.assertRaises(hwkey.HwKeyError):
            kdbx.Database.open(self.file, PW, challenge=broken)
        with self.assertRaises(kdbx.KdbxError):
            kdbx.Database.open(self.file, PW, challenge=lambda seed: b"short")


class TestKdbx31(TempDir):
    def test_open_3_1_and_save_as_kdbx4(self):
        key = SoftYubiKey()
        path = self.path("v3.kdbx")
        write_kdbx3(path, cr=lambda seed: key.respond(hwkey.pad(seed)))
        db = kdbx.Database.open(path, PW, challenge=key.challenger())
        self.assertEqual(db.all_entries()[0].password, "demo-password-1")
        with self.assertRaises(kdbx.InvalidKey):
            kdbx.Database.open(path, PW)
        db.save()  # KDBX 4 now: the key is asked again for the KDF seed
        back = kdbx.Database.open(path, PW, challenge=key.challenger())
        self.assertEqual(back.version[0], 4)


def _run(stdout="", returncode=0, stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class TestBackends(TempDir):
    RESP = "0123456789abcdef0123456789abcdef01234567"

    def which(self, *names):
        return lambda tool: "/usr/bin/" + tool if tool in names else None

    def test_ykchalresp_gets_the_padded_hex_challenge(self):
        with mock.patch.object(hwkey.shutil, "which", self.which("ykchalresp")), \
                mock.patch.object(hwkey.subprocess, "run", return_value=_run(self.RESP + "\n")) as run:
            self.assertEqual(hwkey.challenge(2, b"\x01" * 32), bytes.fromhex(self.RESP))
        argv = run.call_args[0][0]
        self.assertEqual(argv, ["/usr/bin/ykchalresp", "-2", "-x", (b"\x01" * 32 + b"\x20" * 32).hex()])

    def test_falls_back_to_ykman(self):
        runs = [_run("", 1, "Yubikey core error: no yubikey present"), _run("Touch your YubiKey...\n" + self.RESP)]
        with mock.patch.object(hwkey.shutil, "which", self.which("ykchalresp", "ykman")), \
                mock.patch.object(hwkey.subprocess, "run", side_effect=runs) as run:
            self.assertEqual(hwkey.challenge(1, b"\x02" * 32), bytes.fromhex(self.RESP))
        self.assertEqual(run.call_args[0][0][:4], ["/usr/bin/ykman", "otp", "calculate", "1"])

    def test_no_tools_or_no_key(self):
        with mock.patch.object(hwkey.shutil, "which", self.which()):
            self.assertFalse(hwkey.available())
            with self.assertRaisesRegex(hwkey.HwKeyError, "No YubiKey tool"):
                hwkey.challenge(1, b"x")
        with mock.patch.object(hwkey.shutil, "which", self.which("ykchalresp")), \
                mock.patch.object(hwkey.subprocess, "run", return_value=_run("", 1, "no yubikey present")):
            with self.assertRaisesRegex(hwkey.HwKeyError, "slot 1"):
                hwkey.challenge(1, b"x")
        with mock.patch.object(hwkey.shutil, "which", self.which("ykchalresp")), \
                mock.patch.object(hwkey.subprocess, "run", side_effect=subprocess.TimeoutExpired("yk", 30)):
            with self.assertRaisesRegex(hwkey.HwKeyError, "touch"):
                hwkey.challenge(1, b"x")

    def test_bad_slot(self):
        with self.assertRaises(hwkey.HwKeyError):
            hwkey.challenge(3, b"x")


FAKE_YKCHALRESP = """#!/usr/bin/env python3
# Demo stand-in for ykchalresp: HMAC-SHA1 'variable input' mode, demo secret.
import hashlib, hmac, sys
args = sys.argv[1:]
if args[:1] not in (["-1"], ["-2"]) or args[1:2] != ["-x"]:
    sys.exit("usage")
chal = bytes.fromhex(args[2])
data = chal.rstrip(chal[-1:])
print(hmac.new(b"demo-secret-0123456789", data, hashlib.sha1).hexdigest())
"""


class TestRealSubprocess(TempDir):
    """The whole path through a real child process (a fake ykchalresp)."""

    def setUp(self):
        super().setUp()
        import os
        import sys
        bindir = self.path("bin")
        os.mkdir(bindir)
        tool = os.path.join(bindir, "ykchalresp")
        with open(tool, "w") as f:
            f.write(FAKE_YKCHALRESP.replace("/usr/bin/env python3", sys.executable))
        os.chmod(tool, 0o755)
        p = mock.patch.dict(os.environ, {"PATH": bindir})
        p.start()
        self.addCleanup(p.stop)

    def test_create_and_open_through_the_tool(self):
        self.assertEqual(hwkey.backends(), ["ykchalresp"])
        path = self.path("demo.kdbx")
        db = kdbx.Database.create(path, PW, None, "Demo", challenge=hwkey.challenger(2))
        db.set_kdf(kdbx.KDF_ARGON2D, iterations=2, memory=1024 * 1024, parallelism=1)
        db.save()
        back = kdbx.Database.open(path, PW, challenge=hwkey.challenger(2))
        self.assertTrue(back.uses_hardware_key)
        # same answer as the software key with that secret
        soft = SoftYubiKey().challenger()
        kdbx.Database.open(path, PW, challenge=soft)
