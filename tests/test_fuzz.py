"""Seeded, time-bounded mutation fuzzing of the parsers that read untrusted
bytes (stdlib only, demo data only).

Each target gets VELKEY_FUZZ_SECONDS (default 0.5 s) of random mutations of a
valid sample. The only exceptions a parser may raise are its module's own
error types; anything else (IndexError, struct.error, MemoryError…) is a bug.
A failure names the seed and the iteration so it can be replayed:

    VELKEY_FUZZ_SEED=<seed> python3 -m unittest tests.test_fuzz

CI runs a longer pass with VELKEY_FUZZ_SECONDS=20.
"""
import json
import os
import random
import struct
import time
import unittest
from unittest import mock

from tests.helpers import TempDir, demo_entry, fast_db, group
from tests.test_browser import nav, snss
from tests.test_kdbx_hardening import join_v4, split_v4
from velkey import browser, kdbx

SECONDS = float(os.environ.get("VELKEY_FUZZ_SECONDS", "0.5"))
SEED = int(os.environ.get("VELKEY_FUZZ_SEED", "20261201"))
INTERESTING = [0, 1, 0x7F, 0x80, 0xFF]
INTERESTING32 = [0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0xFFFFFFF0, 64, 4096]


def mutate(rng, data):
    """One to four random edits: bit flips, interesting bytes / 32-bit
    values, inserts, deletes, duplicated chunks, truncation."""
    b = bytearray(data)
    for _ in range(rng.randint(1, 4)):
        op = rng.randrange(8)
        n = len(b)
        if n == 0:
            b += bytes([rng.randrange(256)])
            continue
        i = rng.randrange(n)
        if op == 0:
            b[i] ^= 1 << rng.randrange(8)
        elif op == 1:
            b[i] = rng.choice(INTERESTING)
        elif op == 2 and n >= 4:
            i = rng.randrange(n - 3)
            b[i:i + 4] = struct.pack("<I", rng.choice(INTERESTING32))
        elif op == 3:
            b[i:i] = bytes(rng.randrange(256) for _ in range(rng.randint(1, 16)))
        elif op == 4:
            del b[i:i + rng.randint(1, 16)]
        elif op == 5:
            j = rng.randrange(n)
            b[i:i] = b[j:j + rng.randint(1, 32)]
        elif op == 6:
            del b[i:]
        else:
            b[i] = rng.randrange(256)
    return bytes(b)


class FuzzCase(TempDir):
    def fuzz(self, name, sample, parse, allowed=()):
        seed = SEED + sum(map(ord, name))
        rng = random.Random(seed)
        parse(sample)  # the unmutated sample must parse
        deadline = time.monotonic() + SECONDS
        n = 0
        while time.monotonic() < deadline:
            data = mutate(rng, sample)
            n += 1
            try:
                parse(data)
            except allowed:
                pass
            except Exception as e:  # noqa
                self.fail("%s: %s: %s on iteration %d (seed %d, input %d bytes: %s…)"
                          % (name, type(e).__name__, e, n, SEED, len(data), data[:48].hex()))
        return n


# ------------------------------------------------------------------- samples
def lz4_literals(raw):
    """A valid LZ4 block holding `raw` as one literal run (no matches)."""
    n = len(raw)
    if n < 15:
        return bytes([n << 4]) + raw
    rest, out = n - 15, bytearray([0xF0])
    while rest >= 255:
        out.append(255)
        rest -= 255
    out.append(rest)
    return bytes(out) + raw


def jsonlz4(obj):
    raw = json.dumps(obj).encode()
    return b"mozLz40\0" + struct.pack("<I", len(raw)) + lz4_literals(raw)


FIREFOX = {"windows": [{"selected": 2, "tabs": [
    {"index": 1, "entries": [{"url": "https://shop.example.com/login", "title": "Example Shop"}]},
    {"index": 2, "entries": [{"url": "https://example.com/", "title": "Example"},
                             {"url": "https://mail.example.com/", "title": "Example Mail"}]},
]}]}


class TestFuzzBrowser(FuzzCase):
    def test_snss(self):
        sample = snss((0, struct.pack("<ii", 1, 7)), (2, struct.pack("<ii", 7, 0)), (8, struct.pack("<ii", 1, 0)),
                      nav(7, 0, "https://shop.example.com/login", "Example Shop"),
                      (7, struct.pack("<ii", 7, 0)),
                      nav(8, 0, "https://mail.example.com/", "Example Mail"), (16, struct.pack("<iq", 8, 0)))
        self.assertTrue(browser._chromium_tabs(sample))
        self.fuzz("snss", sample, browser._chromium_tabs)

    def test_lz4_block(self):
        # literals, then a short and an overlapping match
        sample = bytes([0x52]) + b"hello" + struct.pack("<H", 5) + bytes([0x13]) + b"!" + struct.pack("<H", 1) + \
            bytes([0x50]) + b"world"
        self.assertEqual(browser._lz4_block(sample), b"hellohelloh" + b"!" * 8 + b"world")
        self.fuzz("lz4", sample, browser._lz4_block, browser.SessionFileError)

    def test_jsonlz4_session(self):
        sample = jsonlz4(FIREFOX)
        self.assertEqual(len(browser._firefox_tabs(sample)), 2)
        self.fuzz("jsonlz4", sample, browser._firefox_tabs)

    def test_lz4_output_is_bounded(self):
        bomb = bytes([0x1F]) + b"A" + struct.pack("<H", 1) + b"\xff" * 4000 + b"\x00"
        with self.assertRaises(browser.SessionFileError):
            browser._lz4_block(bomb, max_out=1024)
        self.assertEqual(browser._firefox_tabs(b"mozLz40\0" + struct.pack("<I", 10) + bomb), [])


class TestFuzzKdbx(FuzzCase):
    def setUp(self):
        super().setUp()
        path = self.path("demo.kdbx")
        db = fast_db(path)
        demo_entry(group(db, "Internet")).set_attachments([("demo.txt", b"demo attachment")])
        db.save()
        with open(path, "rb") as f:
            self.file = f.read()
        self.kdf = kdbx.write_variant_dict(db.kdf)
        self.composite = db._composite
        # keep mutated KDF settings cheap: anything bigger is refused quickly
        for name, val in (("ARGON2_MAX_MEMORY", 8 * 1024 ** 2), ("ARGON2_MAX_WORK", 32 * 1024 ** 2),
                          ("ARGON2_MAX_PARALLELISM", 4), ("AES_KDF_MAX_ROUNDS", 100000)):
            p = mock.patch.object(kdbx, name, val)
            p.start()
            self.addCleanup(p.stop)

    def test_variant_dict(self):
        self.fuzz("variant_dict", self.kdf, kdbx.read_variant_dict, kdbx.KdbxError)

    def test_inner_header(self):
        key = b"k" * 64
        sample = (b"\x01" + struct.pack("<i", 4) + struct.pack("<I", 3) + b"\x02" + struct.pack("<i", 64) + key +
                  b"\x03" + struct.pack("<i", 6) + b"\x01demo\n" + b"\x00" + struct.pack("<i", 0) + b"<KeePassFile/>")
        self.assertEqual(kdbx.parse_inner_header(sample)[2], [[b"demo\n", True]])
        self.fuzz("inner_header", sample, kdbx.parse_inner_header, kdbx.KdbxError)

    def test_whole_file_and_outer_header(self):
        prefix, fields, _rest = split_v4(self.file)
        hlen = len(join_v4(prefix, fields, b"")) + 64  # outer header + its SHA-256 and HMAC
        head, body = self.file[:hlen], self.file[hlen:]

        def load(data):
            db = kdbx.Database()
            db._set_key("demo-master", None)
            db._load(data)
        # header mutations reach the field loop, KDF checks and HMAC check
        self.fuzz("kdbx_header", head, lambda h: load(h + body), kdbx.KdbxError)
        # anywhere in the file (mostly stopped by the block HMACs)
        self.fuzz("kdbx_file", self.file, load, kdbx.KdbxError)
