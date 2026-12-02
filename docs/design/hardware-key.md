# Design note: YubiKey challenge-response (experimental)

Code: [`velkey/hwkey.py`](../../velkey/hwkey.py) (talking to the key) and the key handling in
[`velkey/kdbx.py`](../../velkey/kdbx.py). Tests: [`tests/test_hwkey.py`](../../tests/test_hwkey.py).

## Compatibility with KeePassXC

Checked against KeePassXC's source (`CompositeKey.cpp`, `Kdbx3Reader.cpp`,
`YubiKeyInterfaceUSB.cpp`):

- The challenge is padded to 64 bytes; every pad byte holds the pad length (a 32-byte seed gets 32
  bytes of `0x20`). In the YubiKey's variable-input HMAC mode, trailing copies of the last byte are
  ignored.
- **KDBX 4:** challenge = KDF seed (`S`). Composite key =
  `SHA256(SHA256(password) ‖ keyfile hash ‖ SHA256(response))`, then the KDF.
- **KDBX 3.1:** challenge = master seed. The KDF runs on the composite key without the hardware key,
  and the final key is `SHA256(master seed ‖ SHA256(response) ‖ transformed key)`. Velkey saves
  as KDBX 4, so the key is asked again on the first save of such a file.

Velkey keeps the KDF seed across ordinary saves and reuses the derived key, so the YubiKey is only
touched when unlocking and after the master key or KDF settings change.

## Backends

Only Yubico's command-line tools, whichever is installed: `ykchalresp -<slot> -x <hex>`, then
`ykman otp calculate <slot> <hex>`. The 64-byte padded challenge is always sent, so neither tool
pads it again. No USB code runs inside Velkey. A direct USB (hidapi) backend and OnlyKey support
were left out: they need a hand-written low-level protocol that could not be tested here.

## Safety

- The slot number per file is remembered in the settings (not a secret); the response never is.
- Before a database is created or re-keyed with a hardware key, Velkey challenges the key once, so a
  slot that is not set up cannot lock the user out.
- Until verified on real hardware with KeePassXC, the user guide ([docs/guide.md](../guide.md#yubikey-unlock-experimental)) marks the feature experimental and
  advises keeping an unprotected copy.
