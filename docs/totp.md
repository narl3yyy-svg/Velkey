# Two-factor codes (TOTP)

1. On the website, start setting up an **authenticator app**. Next to the QR code there is usually a link like *"Can't scan it?"* that shows the **setup key**.
2. In Velkey, edit the entry (<kbd>Enter</kbd>) and open the **OTP** tab.
3. Paste the **setup key** (e.g. `JBSW Y3DP EHPK 3PXP`) or a full `otpauth://` link. The live code appears under *Current code*.
4. Click **OK**, then type the code from Velkey into the website to finish setup.

> [!TIP]
> Paste the **setup key**, not the 6-digit code. Velkey warns you if you paste a code by mistake. If you copy a code with only a few seconds left, Velkey copies the next code instead, so it doesn't expire before you can paste it.

Codes are stored in the standard KeePass 2.47+ format, so they work in KeePass, KeePassXC and mobile apps too. Velkey also reads codes created by KeePassXC, KeeOtp and Steam Guard.

---

[← Back to the README](../README.md)
