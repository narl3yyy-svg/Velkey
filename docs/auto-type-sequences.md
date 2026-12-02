# Custom Auto-Type sequences

For two-step logins, 2FA and special keys.

The default sequence is `{USERNAME}{TAB}{PASSWORD}{ENTER}`. Override it per group or per entry using standard KeePass syntax:

| Code | Types |
|---|---|
| `{USERNAME}` `{PASSWORD}` `{TITLE}` `{URL}` `{NOTES}` | entry fields |
| `{TOTP}` | the current one-time code |
| `{S:Field Name}` | a custom field |
| `{TAB}` `{ENTER}` `{SPACE}` `{BS}` `{DEL}` `{ESC}` `{UP}` `{F1}`… | special keys (`{TAB 3}` repeats) |
| `{DELAY 500}` / `{DELAY=50}` | pause once / set delay between keys (ms) |
| `{CLEARFIELD}` | select all and delete |
| `+` `^` `%` `~` | Shift, Ctrl, Alt, Enter (`^a` = Ctrl+A) |

Example for a two-step login with 2FA:

```
{USERNAME}{ENTER}{DELAY 1500}{PASSWORD}{ENTER}{DELAY 2000}{TOTP}{ENTER}
```

---

[← Back to the README](../README.md)
