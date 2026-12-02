"""Untrusted-file hardening of the KDBX reader (demo data only)."""
import base64
import io
import os
import struct
from pathlib import Path
from unittest import mock

from tests.helpers import TempDir, demo_entry, fast_db, group
from velkey import crypto, kdbx

PW = "demo-master"


# ------------------------------------------------------------- KDBX 4 headers
def split_v4(raw):
    """(prefix 12 bytes, [(fid, value)], rest after the end field)."""
    r = io.BytesIO(raw)
    prefix = r.read(12)
    fields = []
    while True:
        fid = r.read(1)[0]
        ln = struct.unpack("<I", r.read(4))[0]
        val = r.read(ln)
        fields.append((fid, val))
        if fid == 0:
            break
    return prefix, fields, r.read()


def join_v4(prefix, fields, rest):
    out = prefix
    for fid, val in fields:
        out += bytes([fid]) + struct.pack("<I", len(val)) + val
    return out + rest


def with_kdf(raw, **changes):
    prefix, fields, rest = split_v4(raw)
    out = []
    for fid, val in fields:
        if fid == 11:
            d = kdbx.read_variant_dict(val)
            for k, (t, v) in changes.items():
                d[k] = (t, v)
            val = kdbx.write_variant_dict(d)
        out.append((fid, val))
    return join_v4(prefix, out, rest)


# ------------------------------------------------------- KDBX 3.1 test writer
XML3 = """<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<KeePassFile><Meta><Generator>Velkey tests</Generator>{hh}<DatabaseName>Demo</DatabaseName></Meta>
<Root><Group><UUID>{gid}</UUID><Name>Demo</Name>
<Entry><UUID>{eid}</UUID><String><Key>Title</Key><Value>Example Shop</Value></String>
<String><Key>UserName</Key><Value>alex@example.com</Value></String>
<String><Key>Password</Key><Value Protected="False">demo-password-1</Value></String></Entry>
</Group></Root></KeePassFile>"""


def write_kdbx3(path, password=PW, comment=b"demo", header_hash="auto", tamper_comment=None, cr=None):
    """A minimal KDBX 3.1 file (AES, AES-KDF, no compression). With
    tamper_comment the header is changed after HeaderHash was computed."""
    seed, tseed, iv, start = os.urandom(32), os.urandom(32), os.urandom(16), os.urandom(32)
    rounds = 100

    def header(cmt):
        h = struct.pack("<IIHH", kdbx.SIG1, kdbx.SIG2, 1, 3)
        for fid, val in [(1, cmt), (2, kdbx.CIPHER_AES), (3, struct.pack("<I", 0)), (4, seed), (5, tseed),
                         (6, struct.pack("<Q", rounds)), (7, iv), (8, os.urandom(32)), (9, start),
                         (10, struct.pack("<I", 2)), (0, b"\r\n\r\n")]:
            h += bytes([fid]) + struct.pack("<H", len(val)) + val
        return h

    hdr = header(comment)
    hh = ""
    if header_hash == "auto":
        hh = "<HeaderHash>%s</HeaderHash>" % base64.b64encode(crypto.sha256(hdr)).decode()
    elif header_hash:
        hh = "<HeaderHash>%s</HeaderHash>" % header_hash
    xml = XML3.format(hh=hh, gid=base64.b64encode(os.urandom(16)).decode(),
                      eid=base64.b64encode(os.urandom(16)).decode()).encode()
    blocks = struct.pack("<I32sI", 0, crypto.sha256(xml), len(xml)) + xml
    blocks += struct.pack("<I32sI", 1, bytes(32), 0)
    # KeePassXC KDBX 3.1 with a hardware key: SHA-256 of its answer to the
    # master seed sits between master seed and derived key
    extra = crypto.sha256(cr(seed)) if cr else b""
    key = crypto.sha256(seed + extra + crypto.aes_kdf(kdbx.composite_key(password, None), tseed, rounds))
    payload = crypto.aes_cbc_encrypt(key, iv, start + blocks)
    if tamper_comment is not None:
        hdr = header(tamper_comment)
    Path(path).write_bytes(hdr + payload)


class TestKdbx31HeaderHash(TempDir):
    def test_plain_3_1_file_opens(self):
        path = self.path("v3.kdbx")
        write_kdbx3(path, header_hash=None)
        db = kdbx.Database.open(path, PW)
        self.assertEqual([e.title for e in db.all_entries()], ["Example Shop"])

    def test_matching_header_hash_opens(self):
        path = self.path("v3.kdbx")
        write_kdbx3(path)
        db = kdbx.Database.open(path, PW)
        self.assertEqual(db.version, (3, 1))
        self.assertEqual(db.all_entries()[0].password, "demo-password-1")

    def test_tampered_header_is_rejected(self):
        path = self.path("v3.kdbx")
        write_kdbx3(path, comment=b"demo", tamper_comment=b"evil")
        with self.assertRaisesRegex(kdbx.KdbxError, "Header checksum mismatch"):
            kdbx.Database.open(path, PW)

    def test_garbage_header_hash_is_rejected(self):
        path = self.path("v3.kdbx")
        write_kdbx3(path, header_hash="not base64!")
        with self.assertRaises(kdbx.KdbxError):
            kdbx.Database.open(path, PW)


class TestKdfLimits(TempDir):
    def setUp(self):
        super().setUp()
        self.file = self.path("demo.kdbx")
        db = fast_db(self.file)
        demo_entry(group(db, "Internet"))
        db.save()
        self.raw = Path(self.file).read_bytes()

    def open_with(self, allow=False, **changes):
        Path(self.file).write_bytes(with_kdf(self.raw, **changes))
        return kdbx.Database.open(self.file, PW, allow_expensive_kdf=allow)

    def test_huge_memory_asks_first_and_never_derives(self):
        with mock.patch.object(crypto, "argon2", side_effect=AssertionError("must not run")):
            with self.assertRaises(kdbx.KdfTooExpensive) as cm:
                self.open_with(M=(kdbx.VD_UINT64, 64 * 1024 ** 3))
        self.assertIn("64 GB", str(cm.exception))

    def test_too_many_lanes_and_passes(self):
        with self.assertRaises(kdbx.KdfTooExpensive):
            self.open_with(P=(kdbx.VD_UINT32, 1000), M=(kdbx.VD_UINT64, 1000 * 8 * 1024))
        with self.assertRaises(kdbx.KdfTooExpensive) as cm:
            self.open_with(I=(kdbx.VD_UINT64, 10 ** 6), M=(kdbx.VD_UINT64, 1024 ** 3))
        self.assertIn("very long unlock", str(cm.exception))

    def test_aes_kdf_rounds(self):
        d = kdbx.read_variant_dict(split_v4(self.raw)[1][[f for f, _ in split_v4(self.raw)[1]].index(11)][1])
        with self.assertRaises(kdbx.KdfTooExpensive):
            self.open_with(**{"$UUID": (kdbx.VD_BYTES, kdbx.KDF_AES), "R": (kdbx.VD_UINT64, 2 ** 40),
                              "S": d["S"]})

    def test_absurd_values_are_rejected_outright(self):
        for key, t in (("M", kdbx.VD_UINT64), ("I", kdbx.VD_UINT64), ("P", kdbx.VD_UINT32)):
            with self.subTest(key=key):
                with self.assertRaises(kdbx.KdbxError) as cm:
                    self.open_with(**{key: (t, 0)})
                self.assertNotIsInstance(cm.exception, kdbx.KdfTooExpensive)

    def test_allowed_after_confirmation(self):
        with mock.patch.object(kdbx, "ARGON2_MAX_MEMORY", 512 * 1024):
            with self.assertRaises(kdbx.KdfTooExpensive):
                self.open_with()
            db = self.open_with(allow=True)
        self.assertEqual(len(db.all_entries()), 1)

    def test_normal_settings_are_not_flagged(self):
        kdbx.check_kdf({"$UUID": (kdbx.VD_BYTES, kdbx.KDF_ARGON2ID), "S": (kdbx.VD_BYTES, bytes(32)),
                        "M": (kdbx.VD_UINT64, 1024 ** 3), "I": (kdbx.VD_UINT64, 10),
                        "P": (kdbx.VD_UINT32, 8), "V": (kdbx.VD_UINT32, 0x13)})
        kdbx.check_kdf({"$UUID": (kdbx.VD_BYTES, kdbx.KDF_AES), "S": (kdbx.VD_BYTES, bytes(32)),
                        "R": (kdbx.VD_UINT64, 60000)})


class TestMalformedInput(TempDir):
    def setUp(self):
        super().setUp()
        self.file = self.path("demo.kdbx")
        fast_db(self.file).save()
        self.raw = Path(self.file).read_bytes()

    def opens_cleanly_or_fails(self, data):
        Path(self.file).write_bytes(data)
        try:
            kdbx.Database.open(self.file, PW)
        except kdbx.KdbxError:
            pass

    def test_truncated_files(self):
        for n in list(range(0, 300, 7)) + [len(self.raw) - 1, len(self.raw) - 33]:
            with self.subTest(n=n):
                self.opens_cleanly_or_fails(self.raw[:n])

    def test_oversized_header_field_length(self):
        prefix, fields, rest = split_v4(self.raw)
        bad = prefix + bytes([2]) + struct.pack("<I", 0xFFFFFFF0) + b"x" * 10
        with self.assertRaisesRegex(kdbx.KdbxError, "Truncated header"):
            Path(self.file).write_bytes(bad)
            kdbx.Database.open(self.file, PW)

    def test_variant_dict_lengths(self):
        good = kdbx.write_variant_dict({"I": (kdbx.VD_UINT64, 2)})
        for bad in (b"", b"\x00", good[:-3],
                    good[:2] + bytes([kdbx.VD_UINT64]) + struct.pack("<i", -1),
                    good[:2] + bytes([kdbx.VD_UINT64]) + struct.pack("<i", 1) + b"I" + struct.pack("<i", 10 ** 9),
                    good[:2] + bytes([kdbx.VD_UINT64]) + struct.pack("<i", 1) + b"I" + struct.pack("<i", 3) + b"abc",
                    good[:2] + bytes([kdbx.VD_STRING]) + struct.pack("<i", 1) + b"\xff" + struct.pack("<i", 0)):
            with self.subTest(bad=bad):
                with self.assertRaises(kdbx.KdbxError):
                    kdbx.read_variant_dict(bad)
        self.assertEqual(kdbx.read_variant_dict(good)["I"], (kdbx.VD_UINT64, 2))
