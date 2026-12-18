#!/usr/bin/env python3
"""
Watch e-Solat's zone list for changes: new or removed zone codes, or a
zone's description changing (its districts).

JAKIM told us (18 Nov 2026) that e-Solat will move Selangor to 9 district
zones following Jabatan Mufti Negeri Selangor, without a date. fetch_jakim.py
only fetches zones we already know, so new codes would otherwise go unseen.

The list is the zone dropdown on e-Solat's prayer-times page; the last seen
list is in sources/jakim/esolat_zones.json.

Usage: python3 scripts/check_esolat_zones.py [--update]
  Prints the differences. Exit 0: unchanged; 1: changed; 2: couldn't read
  the list. --update saves the current list as the last seen one.
"""

import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(ROOT, "sources", "jakim", "esolat_zones.json")
PAGE = "https://www.e-solat.gov.my/index.php?siteId=24&pageId=24"
# <option value='SGR01' data-parent='10' class='hs'>SGR01 - Gombak, ...</option>
OPTION = re.compile(r"value='([A-Z]{3,5}\d{2})'[^>]*>\s*\1\s*-\s*([^<]*)<")
MIN_ZONES = 50  # fewer means the page changed shape, not the zones


def current_zones():
    req = urllib.request.Request(PAGE, headers={"User-Agent": "Simplesolat/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        page = resp.read().decode("utf-8", "replace")
    zones = {}
    for code, desc in OPTION.findall(page):
        zones[code] = re.sub(r"\s+", " ", desc).strip()
    return zones


def main():
    update = "--update" in sys.argv[1:]
    try:
        now = current_zones()
    except Exception as e:  # network or server error
        print(f"Couldn't read e-Solat's zone list: {e}")
        sys.exit(2)
    if len(now) < MIN_ZONES:
        print(f"Only {len(now)} zones found on {PAGE}: the page may have changed")
        sys.exit(2)

    before = {}
    if os.path.exists(SNAPSHOT):
        with open(SNAPSHOT) as f:
            before = json.load(f)

    added = sorted(set(now) - set(before))
    removed = sorted(set(before) - set(now))
    changed = sorted(c for c in set(now) & set(before) if now[c] != before[c])
    for c in added:
        print(f"NEW      {c}: {now[c]}")
    for c in removed:
        print(f"REMOVED  {c}: {before[c]}")
    for c in changed:
        print(f"CHANGED  {c}: {before[c]!r} -> {now[c]!r}")
    if not (added or removed or changed):
        print(f"e-Solat zone list unchanged ({len(now)} zones)")

    if update:
        os.makedirs(os.path.dirname(SNAPSHOT), exist_ok=True)
        with open(SNAPSHOT, "w") as f:
            json.dump(dict(sorted(now.items())), f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"Saved {len(now)} zones to {os.path.relpath(SNAPSHOT, ROOT)}")
    sys.exit(1 if (added or removed or changed) and not update else 0)


if __name__ == "__main__":
    main()
