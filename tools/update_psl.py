#!/usr/bin/env python3
"""Refresh velkey/data/public_suffix_list.dat before a release.

Velkey never downloads anything itself. A maintainer fetches the list by hand
and this script turns it into the vendored copy:

    curl -o /tmp/psl.dat https://publicsuffix.org/list/public_suffix_list.dat
    python3 tools/update_psl.py /tmp/psl.dat

Comment lines are dropped (they hold submitters' e-mail addresses, which the
privacy check rejects), except the licence header and the ICANN / PRIVATE
section markers. Rules are kept exactly as published.
"""
import os
import sys

DEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "velkey", "data", "public_suffix_list.dat")
HEADER = """\
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at https://mozilla.org/MPL/2.0/.
//
// Public Suffix List, https://publicsuffix.org/list/public_suffix_list.dat
// Comments removed; refreshed with tools/update_psl.py. Do not edit by hand.
"""


def convert(text):
    out = [HEADER.rstrip("\n")]
    sections = 0
    rules = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("//"):
            if "===BEGIN" in line or "===END" in line:
                out.append(line)
                sections += 1
            continue
        out.append(line.split()[0])
        rules += 1
    if sections != 4 or rules < 5000:
        raise ValueError("this does not look like the full Public Suffix List (%d rules)" % rules)
    return "\n".join(out) + "\n", rules


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        data, rules = convert(f.read())
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    with open(DEST, "w", encoding="utf-8") as f:
        f.write(data)
    print("wrote %d rules to %s" % (rules, os.path.normpath(DEST)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
