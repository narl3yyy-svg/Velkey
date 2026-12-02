# Design note: password health report

Code: [`velkey/health.py`](../../velkey/health.py) (pure, no GTK) and `HealthDialog` in
[`velkey/dialogs/healthreport.py`](../../velkey/dialogs/healthreport.py). Tests: [`tests/test_health.py`](../../tests/test_health.py).

- **Offline, never stored.** Findings exist only while the dialog is open. Reuse is detected by
  grouping salted SHA-256 hashes (fresh salt per run), so the report never keeps password copies.
- **Weak:** `estimate_bits()` (also behind the strength meter and *Find → Weak Passwords*): the old
  character-pool estimate, lowered for runs, alphabet/digit/keyboard-row sequences, and a small built-in
  list of the most common passwords (with leetspeak and digits/symbols around them). Threshold 64 bits,
  as the existing filter.
- **Old:** age of the *password*, not the entry: the oldest version in the newest run of history versions
  with the same password. History can be trimmed, so the real date can only be earlier; the report can
  under-report but never flags a password that was changed recently. Default 12 months, set in the
  dialog (`health_max_age_months`, 0 = off).
- **Expired / expiring:** expiry passed, or within 7 days (as *Find → Entries Expiring in 7 Days*).
- **Exclusions:** KeePassXC's entry CustomData `KnownBad = true`; *Exclude from Report* sets or clears
  it. That flag is the only thing the report ever writes, and only through a normal save.
- Recycle bin entries are left out. A sortable dialog was chosen over a smart filter because one entry
  can have several problems and the details (bits, how many reuses, since when) matter.
