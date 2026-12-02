"""Hardware key (YubiKey) HMAC-SHA1 challenge-response, KeePassXC-compatible.

EXPERIMENTAL: the key maths are tested against a software HMAC-SHA1 key and
follow KeePassXC's source, but have not yet been checked against a real
YubiKey and KeePassXC side by side.

How KeePassXC uses a hardware key (and so does Velkey):

  * The challenge is padded to 64 bytes, each padding byte holding the
    number of padding bytes (32-byte seed -> 32 bytes of 0x20). In the
    YubiKey's "variable input" HMAC mode trailing copies of the last byte are
    ignored, so the key effectively signs the seed.
  * KDBX 4: the challenge is the key-derivation seed. SHA-256 of the
    20-byte response is appended to the password / key-file hashes before
    the composite key is hashed and derived.
  * KDBX 3.1: the challenge is the master seed, and SHA-256 of the response
    goes between master seed and derived key when the final key is hashed.

Velkey talks to the key through Yubico's own command-line tools, whichever
is installed: `ykchalresp` (yubikey-personalization) or `ykman`
(yubikey-manager). Nothing is downloaded and no USB code runs in Velkey.
OnlyKey is not supported yet (those tools only look for YubiKeys).
"""
import shutil
import subprocess

SLOTS = (1, 2)
TIMEOUT = 30  # seconds to touch the key when its slot requires it


class HwKeyError(Exception):
    pass


def pad(challenge):
    """KeePassXC's padding: up to 64 bytes, each pad byte = pad length."""
    n = 64 - len(challenge)
    return challenge + bytes([n]) * n if n > 0 else bytes(challenge)


def _commands(slot, hexchal):
    yk = shutil.which("ykchalresp")
    if yk:
        yield "ykchalresp", [yk, "-%d" % slot, "-x", hexchal]
    ykman = shutil.which("ykman")
    if ykman:
        yield "ykman", [ykman, "otp", "calculate", str(slot), hexchal]


def backends():
    """Names of the installed tools Velkey can use."""
    return [n for n, tool in (("ykchalresp", "ykchalresp"), ("ykman", "ykman")) if shutil.which(tool)]


def available():
    return bool(backends())


def _parse(out):
    lines = [l.strip() for l in (out or "").splitlines() if l.strip()]
    for line in reversed(lines):
        try:
            raw = bytes.fromhex(line)
        except ValueError:
            continue
        if len(raw) == 20:
            return raw
    return None


def challenge(slot, data):
    """HMAC-SHA1 response (20 bytes) of the key in `slot` (1 or 2) to `data`,
    padded like KeePassXC. Blocks until the key answers (touch if needed)."""
    if slot not in SLOTS:
        raise HwKeyError("Hardware key slot must be 1 or 2")
    hexchal = pad(data).hex()
    errors = []
    for name, argv in _commands(slot, hexchal):
        try:
            p = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise HwKeyError("The hardware key did not answer in time (it may be waiting for a touch).")
        except OSError as e:
            errors.append("%s: %s" % (name, e))
            continue
        raw = _parse(p.stdout) if p.returncode == 0 else None
        if raw is not None:
            return raw
        msg = (p.stderr or p.stdout or "").strip().splitlines()
        errors.append("%s: %s" % (name, msg[-1] if msg else "exit code %d" % p.returncode))
    if not errors:
        raise HwKeyError("No YubiKey tool is installed (install yubikey-personalization or yubikey-manager).")
    raise HwKeyError("The hardware key did not answer. Is it plugged in, and is slot %d set up for "
                     "HMAC-SHA1 challenge-response? (%s)" % (slot, "; ".join(errors)))


def challenger(slot):
    """A callable for kdbx: seed bytes -> 20-byte response."""
    def ask(seed):
        return challenge(slot, seed)
    ask.slot = slot
    return ask
